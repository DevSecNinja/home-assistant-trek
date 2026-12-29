"""Map points of the current or next trip for Home Assistant's map card.

One ``geo_location`` entity per itinerary place, stay and (over MCP) booking
endpoint. Places, stays and ideas have ``source: trek`` and booking endpoints
``source: trek_transport``, so the built-in map card can show both through
``geo_location_sources`` and keep far away airports out of its zoom with
``focus: false``. The entities have no unique ID: they
follow the trip and come and go with every coordinator update without
leaving entries in the entity registry. They are built from data the
coordinator already fetched; this adds no TREK requests.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import date, time
from typing import Any, Final

from homeassistant.components.geo_location import GeolocationEvent
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.location import distance

from .api import Accommodation, Place, TripDetail
from .const import OPT_SHOW_UNPLANNED_PLACES
from .coordinator import TrekCoordinator
from .data import TrekConfigEntry, TrekSnapshot
from .entity import device_name

PARALLEL_UPDATES = 0

SOURCE: Final = "trek"
SOURCE_TRANSPORT: Final = "trek_transport"

KIND_PLACE: Final = "place"
KIND_IDEA: Final = "idea"
KIND_STAY: Final = "stay"
KIND_TRANSPORT: Final = "transport"

# TREK's default place categories (lower case) and common variants.
CATEGORY_ICONS: Final[Mapping[str, str]] = {
    "hotel": "mdi:bed",
    "restaurant": "mdi:silverware-fork-knife",
    "food": "mdi:silverware-fork-knife",
    "attraction": "mdi:bank",
    "sights": "mdi:bank",
    "museum": "mdi:bank",
    "shopping": "mdi:shopping",
    "transport": "mdi:bus",
    "activity": "mdi:target",
    "bar/cafe": "mdi:coffee",
    "bar": "mdi:glass-cocktail",
    "cafe": "mdi:coffee",
    "beach": "mdi:beach",
    "nature": "mdi:pine-tree",
    "park": "mdi:pine-tree",
}
KIND_ICONS: Final[Mapping[str, str]] = {
    KIND_PLACE: "mdi:map-marker",
    KIND_IDEA: "mdi:lightbulb-on-outline",
    KIND_STAY: "mdi:bed",
    KIND_TRANSPORT: "mdi:map-marker-path",
}
TRANSPORT_ICONS: Final[Mapping[str, str]] = {
    "flight": "mdi:airplane",
    "train": "mdi:train",
    "bus": "mdi:bus",
    "car": "mdi:car",
    "ferry": "mdi:ferry",
    "cruise": "mdi:ferry",
}


@dataclass(frozen=True, kw_only=True)
class MapPoint:
    """One point on the trip map; ``key`` is stable across updates."""

    key: str
    kind: str
    placeholders: Mapping[str, str]
    latitude: float
    longitude: float
    icon: str
    attributes: Mapping[str, Any]


def _iso(value: date | time | None) -> str | None:
    if isinstance(value, time):
        return value.strftime("%H:%M")
    return value.isoformat() if value is not None else None


def _small(**attributes: Any) -> dict[str, Any]:
    return {name: value for name, value in attributes.items() if value is not None}


def _place_icon(kind: str, category: str | None) -> str:
    return CATEGORY_ICONS.get((category or "").strip().lower(), KIND_ICONS[kind])


def _coords(lat: float | None, lng: float | None) -> tuple[float, float] | None:
    return (lat, lng) if lat is not None and lng is not None else None


def _place_points(detail: TripDetail, *, ideas: bool) -> Iterator[MapPoint]:
    title = detail.trip.title
    for day in detail.days:
        for place in day.places:
            if (coords := _coords(place.latitude, place.longitude)) is None:
                continue
            yield MapPoint(
                key=f"place-{day.day_number}-{place.name}-{coords}",
                kind=KIND_PLACE,
                placeholders={"day": str(day.day_number), "name": place.name},
                latitude=coords[0],
                longitude=coords[1],
                icon=_place_icon(KIND_PLACE, place.category),
                attributes=_small(
                    trip=title,
                    day=day.day_number,
                    date=_iso(day.date),
                    time=_iso(place.start_time),
                    end_time=_iso(place.end_time),
                    address=place.address,
                    category=place.category,
                ),
            )
    if not ideas:
        return
    for place in detail.unplanned_places:
        if (coords := _coords(place.latitude, place.longitude)) is None:
            continue
        yield _idea_point(title, place, coords)


def _idea_point(title: str, place: Place, coords: tuple[float, float]) -> MapPoint:
    return MapPoint(
        key=f"idea-{place.name}-{coords}",
        kind=KIND_IDEA,
        placeholders={"name": place.name},
        latitude=coords[0],
        longitude=coords[1],
        icon=_place_icon(KIND_IDEA, place.category),
        attributes=_small(trip=title, address=place.address, category=place.category),
    )


def _stay_point(title: str, stay: Accommodation) -> MapPoint | None:
    if (coords := _coords(stay.latitude, stay.longitude)) is None:
        return None
    return MapPoint(
        key=f"stay-{stay.name}-{coords}",
        kind=KIND_STAY,
        placeholders={"name": stay.name},
        latitude=coords[0],
        longitude=coords[1],
        icon=KIND_ICONS[KIND_STAY],
        attributes=_small(
            trip=title,
            date=_iso(stay.start_date),
            end_date=_iso(stay.end_date),
            time=_iso(stay.check_in),
            end_time=_iso(stay.check_out),
            address=stay.address,
        ),
    )


def _transport_points(detail: TripDetail) -> Iterator[MapPoint]:
    title = detail.trip.title
    for reservation in detail.reservations:
        for endpoint in reservation.endpoints:
            coords = (endpoint.latitude, endpoint.longitude)
            yield MapPoint(
                key=f"transport-{endpoint.code or endpoint.name}-{coords}",
                kind=KIND_TRANSPORT,
                placeholders={"name": endpoint.name},
                latitude=coords[0],
                longitude=coords[1],
                icon=TRANSPORT_ICONS.get(reservation.type, KIND_ICONS[KIND_TRANSPORT]),
                attributes=_small(
                    trip=title, category=reservation.type, code=endpoint.code
                ),
            )


def map_points(
    snapshot: TrekSnapshot, *, transport: bool, ideas: bool
) -> dict[str, MapPoint]:
    """Return the map points of the focus trip by key; the first one wins."""
    detail = snapshot.focus
    if detail is None:
        return {}
    points: list[MapPoint] = list(_place_points(detail, ideas=ideas))
    points.extend(
        point
        for stay in detail.accommodations
        if (point := _stay_point(detail.trip.title, stay)) is not None
    )
    if transport:
        points.extend(_transport_points(detail))
    found: dict[str, MapPoint] = {}
    for point in points:
        found.setdefault(f"{detail.trip.id}-{point.key}", point)
    return found


class TrekMapPoint(GeolocationEvent):
    """A place, stay or booking endpoint of the trip on the map.

    Without a unique ID the entity has no device, so ``account`` (the device
    name) tells the points of several TREK accounts apart.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_unit_of_measurement = UnitOfLength.KILOMETERS

    def __init__(
        self, coordinator: TrekCoordinator, account: str, point: MapPoint
    ) -> None:
        """Show ``point``; the distance is set once the entity is added."""
        self._coordinator = coordinator
        self._account = account
        self._set_point(point)

    def _set_point(self, point: MapPoint) -> None:
        # The key (kind, code or name, coordinates) stays the same, but the
        # icon and details can change between refreshes. A new name gets a
        # new entity (see async_setup_entry).
        self._point = point
        self._attr_source = SOURCE_TRANSPORT if point.kind == KIND_TRANSPORT else SOURCE
        self._attr_translation_key = point.kind
        self._attr_translation_placeholders = dict(point.placeholders)
        self._attr_icon = point.icon
        self._attr_latitude = point.latitude
        self._attr_longitude = point.longitude

    @property
    def placeholders(self) -> Mapping[str, str]:
        """Return the name placeholders the entity was added with."""
        return self._point.placeholders

    @property
    def available(self) -> bool:
        """Follow the last coordinator refresh, like the other entities."""
        return self._coordinator.last_update_success

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the account, the kind and the small details of the point."""
        return {
            "account": self._account,
            "kind": self._point.kind,
            **self._point.attributes,
        }

    async def async_added_to_hass(self) -> None:
        """Measure the distance from home."""
        self._attr_distance = self._distance_km()

    def _distance_km(self) -> float | None:
        meters = distance(
            self.hass.config.latitude,
            self.hass.config.longitude,
            self._point.latitude,
            self._point.longitude,
        )
        return meters / 1000 if meters is not None else None

    @callback
    def async_update_point(self, point: MapPoint) -> None:
        """Take the name and details of the same point after a refresh."""
        self._set_point(point)
        if self.hass is not None:
            self._attr_distance = self._distance_km()
            self.async_write_ha_state()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrekConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Keep one entity per map point of the focus trip."""
    coordinator = entry.runtime_data.coordinator
    transport = entry.runtime_data.client.supports_transport_points
    ideas = bool(entry.options.get(OPT_SHOW_UNPLANNED_PLACES, False))
    account = device_name(entry)
    entities: dict[str, TrekMapPoint] = {}

    @callback
    def async_sync() -> None:
        points = map_points(coordinator.data, transport=transport, ideas=ideas)
        for key in entities.keys() - points.keys():
            gone = entities.pop(key)
            hass.async_create_task(gone.async_remove(force_remove=True))
        new: list[TrekMapPoint] = []
        for key, point in points.items():
            existing = entities.get(key)
            if existing is not None and existing.placeholders == point.placeholders:
                existing.async_update_point(point)
                continue
            # A renamed point gets a new entity: Home Assistant doesn't
            # refresh the name of an entity after it was added.
            if existing is not None:
                hass.async_create_task(existing.async_remove(force_remove=True))
            entities[key] = TrekMapPoint(coordinator, account, point)
            new.append(entities[key])
        if new:
            async_add_entities(new)

    async_sync()
    entry.async_on_unload(coordinator.async_add_listener(async_sync))
