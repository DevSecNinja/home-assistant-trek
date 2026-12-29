"""Sensors for the TREK integration."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfLength, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import TrekClient, Trip
from .data import TrekConfigEntry, TrekSnapshot, TripStatus
from .entity import TrekEntity
from .scopes import blocked_entity_keys

PARALLEL_UPDATES = 0

BUCKET_LIST_MAX_ITEMS = 50

type SensorValue = str | int | float | datetime | None


@dataclass(frozen=True, kw_only=True)
class TrekSensorEntityDescription(SensorEntityDescription):
    """Describes a TREK sensor.

    ``exists_fn`` decides at setup (first refresh) whether the entity is
    created at all.
    """

    value_fn: Callable[[TrekSnapshot], SensorValue]
    attr_fn: Callable[[TrekSnapshot], Mapping[str, Any] | None] = lambda _: None
    unit_fn: Callable[[TrekSnapshot], str | None] | None = None
    exists_fn: Callable[[TrekClient, TrekSnapshot], bool] = lambda _c, _s: True


def _trip_attrs(trip: Trip | None) -> dict[str, Any] | None:
    if trip is None:
        return None
    return {
        "trip_id": trip.id,
        "start_date": trip.start_date.isoformat() if trip.start_date else None,
        "end_date": trip.end_date.isoformat() if trip.end_date else None,
        "currency": trip.currency,
    }


def _next_trip_attrs(data: TrekSnapshot) -> dict[str, Any] | None:
    if data.upcoming is None:
        return None
    packing = data.upcoming.packing
    departure = data.next_departure
    return {
        **(_trip_attrs(data.upcoming.trip) or {}),
        "departure": departure.isoformat() if departure else None,
        "packing_packed": (
            sum(item.checked for item in packing) if packing is not None else None
        ),
        "packing_total": len(packing) if packing is not None else None,
    }


def _last_trip_attrs(data: TrekSnapshot) -> dict[str, Any] | None:
    if (attrs := _trip_attrs(data.last)) is None:
        return None
    if data.last_countries is not None:
        attrs["countries"] = list(data.last_countries)
    return attrs


def _current_day(data: TrekSnapshot) -> int | None:
    if data.current is None or data.current.trip.start_date is None:
        return None
    return (data.today - data.current.trip.start_date).days + 1


def _current_day_attrs(data: TrekSnapshot) -> dict[str, Any] | None:
    if data.current is None:
        return None
    trip = data.current.trip
    if trip.start_date is None or trip.end_date is None:
        return None
    return {"days_total": (trip.end_date - trip.start_date).days + 1}


def _days_until_next(data: TrekSnapshot) -> int | None:
    if data.upcoming is None or data.upcoming.trip.start_date is None:
        return None
    return (data.upcoming.trip.start_date - data.today).days


def _days_since_last(data: TrekSnapshot) -> int | None:
    if data.last is None or data.last.end_date is None:
        return None
    return (data.today - data.last.end_date).days


def _focus_trip_id(data: TrekSnapshot) -> dict[str, Any] | None:
    if (focus := data.focus) is None:
        return None
    return {"trip_id": focus.trip.id}


def _next_reservation_attrs(data: TrekSnapshot) -> dict[str, Any] | None:
    if (nxt := data.next_reservation) is None:
        return None
    res = nxt.reservation
    return {
        "type": res.type,
        "start": nxt.start.isoformat(),
        "end": nxt.end.isoformat() if nxt.end else None,
        "location": res.location,
        "status": res.status,
        "trip": nxt.trip.title,
    }


def _bucket_attrs(data: TrekSnapshot) -> dict[str, Any] | None:
    if data.bucket_list is None:
        return None
    return {"items": [item.name for item in data.bucket_list[:BUCKET_LIST_MAX_ITEMS]]}


def _budget_total(data: TrekSnapshot) -> float | None:
    if (focus := data.focus) is None or focus.budget is None:
        return None
    return focus.budget.total


def _budget_unit(data: TrekSnapshot) -> str | None:
    if (focus := data.focus) is None:
        return None
    if focus.budget is not None and focus.budget.currency:
        return focus.budget.currency
    return focus.trip.currency


def _budget_attrs(data: TrekSnapshot) -> dict[str, Any] | None:
    if (focus := data.focus) is None or focus.budget is None:
        return None
    return {
        "by_category": dict(focus.budget.by_category),
        "unconverted_items": focus.budget.unconverted_count,
    }


def _packing_progress(data: TrekSnapshot) -> int | None:
    """Return the checked percentage; an empty list counts as 0 %."""
    if (focus := data.focus) is None or focus.packing is None:
        return None
    if not focus.packing:
        return 0
    packed = sum(item.checked for item in focus.packing)
    return round(packed * 100 / len(focus.packing))


def _packing_attrs(data: TrekSnapshot) -> dict[str, Any] | None:
    if (focus := data.focus) is None or focus.packing is None:
        return None
    return {
        "packed": sum(item.checked for item in focus.packing),
        "total": len(focus.packing),
    }


def _open_todos(data: TrekSnapshot) -> int | None:
    if (focus := data.focus) is None or focus.todos is None:
        return None
    return sum(not item.checked for item in focus.todos)


def _focus_extra_exists(
    field: str,
) -> Callable[[TrekClient, TrekSnapshot], bool]:
    """Create a focus-trip extra when the transport and TREK provide it.

    Without a focus trip at the first refresh the availability cannot be
    known yet, so the entity is created and reports unknown.
    """

    def _exists(client: TrekClient, data: TrekSnapshot) -> bool:
        if not client.supports_extras:
            return False
        return data.focus is None or getattr(data.focus, field) is not None

    return _exists


def _stats_exists(_client: TrekClient, data: TrekSnapshot) -> bool:
    return data.stats is not None


SENSORS: tuple[TrekSensorEntityDescription, ...] = (
    TrekSensorEntityDescription(
        key="trip_status",
        translation_key="trip_status",
        device_class=SensorDeviceClass.ENUM,
        options=[status.value for status in TripStatus],
        value_fn=lambda data: data.status.value,
    ),
    TrekSensorEntityDescription(
        key="current_trip",
        translation_key="current_trip",
        value_fn=lambda data: data.current.trip.title if data.current else None,
        attr_fn=lambda data: _trip_attrs(data.current.trip if data.current else None),
    ),
    TrekSensorEntityDescription(
        key="current_trip_day",
        translation_key="current_trip_day",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_current_day,
        attr_fn=_current_day_attrs,
    ),
    TrekSensorEntityDescription(
        key="next_trip",
        translation_key="next_trip",
        value_fn=lambda data: data.upcoming.trip.title if data.upcoming else None,
        attr_fn=_next_trip_attrs,
    ),
    TrekSensorEntityDescription(
        key="days_until_next_trip",
        translation_key="days_until_next_trip",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        suggested_display_precision=0,
        value_fn=_days_until_next,
    ),
    TrekSensorEntityDescription(
        key="last_trip",
        translation_key="last_trip",
        value_fn=lambda data: data.last.title if data.last else None,
        attr_fn=_last_trip_attrs,
    ),
    TrekSensorEntityDescription(
        key="days_since_last_trip",
        translation_key="days_since_last_trip",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        suggested_display_precision=0,
        value_fn=_days_since_last,
    ),
    TrekSensorEntityDescription(
        key="trip_departure",
        translation_key="trip_departure",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda data: data.departure,
        attr_fn=_focus_trip_id,
    ),
    TrekSensorEntityDescription(
        key="trip_return",
        translation_key="trip_return",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda data: data.return_,
        attr_fn=_focus_trip_id,
    ),
    TrekSensorEntityDescription(
        key="next_reservation",
        translation_key="next_reservation",
        value_fn=lambda data: (
            data.next_reservation.reservation.title if data.next_reservation else None
        ),
        attr_fn=_next_reservation_attrs,
    ),
    TrekSensorEntityDescription(
        key="next_reservation_start",
        translation_key="next_reservation_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda data: (
            data.next_reservation.start if data.next_reservation else None
        ),
    ),
    TrekSensorEntityDescription(
        key="total_trips",
        translation_key="total_trips",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.stats.total_trips if data.stats else None,
        exists_fn=_stats_exists,
    ),
    TrekSensorEntityDescription(
        key="countries_visited",
        translation_key="countries_visited",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.stats.countries if data.stats else None,
        exists_fn=_stats_exists,
    ),
    TrekSensorEntityDescription(
        key="cities_visited",
        translation_key="cities_visited",
        entity_registry_enabled_default=False,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.stats.cities if data.stats else None,
        exists_fn=_stats_exists,
    ),
    TrekSensorEntityDescription(
        key="places_visited",
        translation_key="places_visited",
        entity_registry_enabled_default=False,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.stats.places if data.stats else None,
        exists_fn=_stats_exists,
    ),
    TrekSensorEntityDescription(
        key="days_travelled",
        translation_key="days_travelled",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        suggested_display_precision=0,
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda data: data.stats.days if data.stats else None,
        exists_fn=_stats_exists,
    ),
    TrekSensorEntityDescription(
        key="distance_travelled",
        translation_key="distance_travelled",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda data: data.stats.distance_km if data.stats else None,
        exists_fn=_stats_exists,
    ),
    TrekSensorEntityDescription(
        key="bucket_list",
        translation_key="bucket_list",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: (
            len(data.bucket_list) if data.bucket_list is not None else None
        ),
        attr_fn=_bucket_attrs,
        exists_fn=lambda _client, data: data.bucket_list is not None,
    ),
    TrekSensorEntityDescription(
        key="trip_budget",
        translation_key="trip_budget",
        device_class=SensorDeviceClass.MONETARY,
        # No state class: the unit follows the focus trip's currency, and
        # statistics cannot combine different currencies.
        value_fn=_budget_total,
        unit_fn=_budget_unit,
        attr_fn=_budget_attrs,
        exists_fn=_focus_extra_exists("budget"),
    ),
    TrekSensorEntityDescription(
        key="packing_progress",
        translation_key="packing_progress",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=_packing_progress,
        attr_fn=_packing_attrs,
        exists_fn=_focus_extra_exists("packing"),
    ),
    TrekSensorEntityDescription(
        key="open_todos",
        translation_key="open_todos",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_open_todos,
        exists_fn=_focus_extra_exists("todos"),
    ),
    TrekSensorEntityDescription(
        key="unread_notifications",
        translation_key="unread_notifications",
        entity_registry_enabled_default=False,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.unread_notifications,
        exists_fn=lambda client, data: (
            client.supports_extras and data.unread_notifications is not None
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrekConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors available at the first refresh.

    Sensors fed only by a scope the credentials lack are not created.
    """
    runtime = entry.runtime_data
    data = runtime.coordinator.data
    blocked = blocked_entity_keys(data.blocked_features)
    async_add_entities(
        TrekSensor(entry, description)
        for description in SENSORS
        if description.key not in blocked
        and description.exists_fn(runtime.client, data)
    )


class TrekSensor(TrekEntity, SensorEntity):
    """A TREK sensor backed by the coordinator snapshot."""

    entity_description: TrekSensorEntityDescription
    # Contract: every attribute is excluded from the recorder (FR-016).
    _unrecorded_attributes = frozenset(
        {
            "trip_id",
            "start_date",
            "end_date",
            "currency",
            "countries",
            "days_total",
            "type",
            "start",
            "end",
            "location",
            "status",
            "trip",
            "items",
            "by_category",
            "unconverted_items",
            "packed",
            "total",
            "departure",
            "packing_packed",
            "packing_total",
        }
    )

    def __init__(
        self, entry: TrekConfigEntry, description: TrekSensorEntityDescription
    ) -> None:
        """Initialise the sensor."""
        super().__init__(entry, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> SensorValue:
        """Return the sensor state."""
        return self.entity_description.value_fn(self.snapshot)

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the static unit, or the focus trip currency for money."""
        if (unit_fn := self.entity_description.unit_fn) is not None:
            return unit_fn(self.snapshot)
        return self.entity_description.native_unit_of_measurement

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Return the attributes of the sensor."""
        return self.entity_description.attr_fn(self.snapshot)
