"""Tests for the TREK trip map (geo_location platform)."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import replace
from datetime import date, datetime, time
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_UNAVAILABLE, Platform
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.trek.api import (
    Accommodation,
    AuthKind,
    Day,
    Place,
    Reservation,
    ReservationEndpoint,
    TrekConnectionError,
    TripDetail,
)
from custom_components.trek.const import OAUTH_SCOPES, OPT_SHOW_UNPLANNED_PLACES
from custom_components.trek.geo_location import TrekMapPoint, map_points

from .common import PAST, UPCOMING, FakeTrekClient, current_detail

AMS = ReservationEndpoint(
    role="from",
    sequence=0,
    name="Amsterdam (AMS)",
    latitude=52.3086,
    longitude=4.7639,
    code="AMS",
)
LIS = ReservationEndpoint(
    role="to",
    sequence=1,
    name="Lisbon (LIS)",
    latitude=38.7813,
    longitude=-9.1359,
    code="LIS",
)


@pytest.fixture(autouse=True)
def only_geo_location_platform() -> Generator[None]:
    """Load only the geo_location platform."""
    with patch("custom_components.trek.PLATFORMS", [Platform.GEO_LOCATION]):
        yield


@pytest.fixture(autouse=True)
def home_in_lisbon(hass: HomeAssistant) -> None:
    """Put Home Assistant at Lisbon's Praca do Comercio."""
    hass.config.latitude = 38.7075
    hass.config.longitude = -9.1364


def map_detail() -> TripDetail:
    """The current trip with coordinates; some entries lack them."""
    detail = current_detail(extras=False)
    return replace(
        detail,
        days=(
            Day(
                date=date(2026, 12, 26),
                day_number=1,
                title="Arrival",
                places=(
                    Place(
                        name="Belem Tower",
                        address="Av. Brasilia",
                        latitude=38.6916,
                        longitude=-9.216,
                        start_time=time(10, 0),
                        end_time=time(11, 30),
                        category="Attraction",
                    ),
                    Place(name="Somewhere", latitude=38.7),
                ),
            ),
            Day(
                date=date(2026, 12, 28),
                day_number=3,
                title=None,
                places=(
                    Place(name="Castle", latitude=38.7139, longitude=-9.1335),
                    Place(name="Castle", latitude=38.7139, longitude=-9.1335),
                ),
            ),
        ),
        unplanned_places=(
            Place(
                name="Pasteis de Belem",
                latitude=38.6975,
                longitude=-9.2032,
                category="Bar/Cafe",
            ),
            Place(name="Unknown spot"),
        ),
        accommodations=(
            replace(detail.accommodations[0], latitude=38.714, longitude=-9.1413),
            Accommodation(
                name="No position",
                address=None,
                start_date=None,
                end_date=None,
                check_in=None,
                check_out=None,
                longitude=-9.14,
            ),
        ),
        reservations=(
            replace(detail.reservations[0], endpoints=(AMS, LIS)),
            detail.reservations[1],
            Reservation(
                title="Train to Sintra",
                type="train",
                status=None,
                location=None,
                start=date(2026, 12, 29),
                end=None,
                endpoints=(
                    replace(LIS, name="Rossio", code=None, latitude=38.7139),
                    replace(LIS, name="Sintra", code=None, latitude=38.7977),
                ),
            ),
            Reservation(
                title="Boat",
                type="kayak",
                status=None,
                location=None,
                start=datetime(2026, 12, 29, 10, 0),
                end=None,
                endpoints=(LIS, replace(LIS, name="Cacilhas", code=None)),
            ),
        ),
    )


def trek_states(hass: HomeAssistant) -> dict[str, State]:
    """The TREK map points of both sources by friendly name."""
    return {
        state.name: state
        for state in hass.states.async_all(Platform.GEO_LOCATION)
        if state.attributes.get("source") in ("trek", "trek_transport")
    }


async def setup(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    client: FakeTrekClient,
    *,
    options: dict[str, Any] | None = None,
) -> None:
    entry.add_to_hass(hass)
    if options:
        hass.config_entries.async_update_entry(entry, options=options)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_places_and_stays(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """API keys show located places and stays; no ideas or registry entries."""
    mock_create_client.details[6] = map_detail()
    await setup(hass, mock_config_entry, mock_create_client)

    states = trek_states(hass)
    assert sorted(states) == ["Day 1: Belem Tower", "Day 3: Castle", "Hotel Avenida"]
    belem = states["Day 1: Belem Tower"]
    assert belem.entity_id == "geo_location.day_1_belem_tower"
    assert belem.state == "7.1"
    assert belem.attributes == {
        "source": "trek",
        "latitude": 38.6916,
        "longitude": -9.216,
        "unit_of_measurement": "km",
        "icon": "mdi:bank",
        "friendly_name": "Day 1: Belem Tower",
        "account": "TREK sso-user",
        "kind": "place",
        "trip": "Lisbon Winter Break",
        "day": 1,
        "date": "2026-12-26",
        "time": "10:00",
        "end_time": "11:30",
        "address": "Av. Brasilia",
        "category": "Attraction",
    }
    assert states["Day 3: Castle"].attributes["icon"] == "mdi:map-marker"
    assert "time" not in states["Day 3: Castle"].attributes
    assert {
        name: value
        for name, value in states["Hotel Avenida"].attributes.items()
        if name not in ("latitude", "longitude", "friendly_name", "source")
    } == {
        "unit_of_measurement": "km",
        "icon": "mdi:bed",
        "account": "TREK sso-user",
        "kind": "stay",
        "trip": "Lisbon Winter Break",
        "date": "2026-12-26",
        "end_date": "2026-12-30",
        "time": "15:00",
        "end_time": "11:00",
        "address": "Av. da Liberdade 1",
    }
    assert not er.async_entries_for_config_entry(
        entity_registry, mock_config_entry.entry_id
    )

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert not trek_states(hass)


async def test_unplanned_places_option(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Ideas with coordinates appear when the option is on."""
    mock_create_client.details[6] = map_detail()
    await setup(
        hass,
        mock_config_entry,
        mock_create_client,
        options={OPT_SHOW_UNPLANNED_PLACES: True},
    )
    idea = trek_states(hass)["Idea: Pasteis de Belem"]
    assert idea.attributes["kind"] == "idea"
    assert idea.attributes["icon"] == "mdi:coffee"
    assert idea.attributes["category"] == "Bar/Cafe"
    assert "Idea: Unknown spot" not in trek_states(hass)


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_transport_points(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """MCP endpoints become points, deduplicated, with an icon by type."""
    mock_create_client.details[6] = map_detail()
    await setup(hass, mock_config_entry, mock_create_client)

    transport = {
        name: state.attributes
        for name, state in trek_states(hass).items()
        if state.attributes["kind"] == "transport"
    }
    assert {name: attrs["icon"] for name, attrs in transport.items()} == {
        "Amsterdam (AMS)": "mdi:airplane",
        "Lisbon (LIS)": "mdi:airplane",
        "Rossio": "mdi:train",
        "Sintra": "mdi:train",
        "Cacilhas": "mdi:map-marker-path",
    }
    assert {attrs["source"] for attrs in transport.values()} == {"trek_transport"}
    assert {
        state.attributes["source"]
        for state in trek_states(hass).values()
        if state.attributes["kind"] != "transport"
    } == {"trek"}
    assert transport["Amsterdam (AMS)"]["code"] == "AMS"
    assert transport["Amsterdam (AMS)"]["category"] == "flight"
    assert "code" not in transport["Rossio"]

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert not trek_states(hass)


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_renamed_transport_point(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """A renamed endpoint keeps its entity (same code and place) but not its name."""
    mock_create_client.details[6] = map_detail()
    await setup(hass, mock_config_entry, mock_create_client)
    entity_id = trek_states(hass)["Amsterdam (AMS)"].entity_id

    detail = map_detail()
    flight = detail.reservations[0]
    mock_create_client.details[6] = replace(
        detail,
        reservations=(
            replace(flight, endpoints=(replace(AMS, name="Schiphol (AMS)"), LIS)),
            *detail.reservations[1:],
        ),
    )
    await mock_config_entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.attributes["friendly_name"] == "Schiphol (AMS)"
    assert "Amsterdam (AMS)" not in trek_states(hass)


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_no_transport_without_bookings_scope(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Without ``reservations:read`` there are no booking endpoints."""
    mock_create_client.details[6] = map_detail()
    mock_create_client.granted_scopes = frozenset(OAUTH_SCOPES) - {"reservations:read"}
    await setup(hass, mock_config_entry, mock_create_client)
    assert all(
        state.attributes["kind"] != "transport" for state in trek_states(hass).values()
    )


async def test_updates_follow_the_trip(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Points are updated in place, added, removed and made unavailable."""
    mock_create_client.details[6] = map_detail()
    await setup(hass, mock_config_entry, mock_create_client)
    coordinator = mock_config_entry.runtime_data.coordinator
    belem_id = trek_states(hass)["Day 1: Belem Tower"].entity_id

    detail = map_detail()
    first = detail.days[0]
    mock_create_client.details[6] = replace(
        detail,
        days=(
            replace(
                first,
                places=(replace(first.places[0], start_time=time(9, 0)),),
            ),
            Day(
                date=date(2026, 12, 29),
                day_number=4,
                title=None,
                places=(Place(name="Sintra", latitude=38.7977, longitude=-9.3906),),
            ),
        ),
    )
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    states = trek_states(hass)
    assert sorted(states) == ["Day 1: Belem Tower", "Day 4: Sintra", "Hotel Avenida"]
    assert states["Day 1: Belem Tower"].entity_id == belem_id
    assert states["Day 1: Belem Tower"].attributes["time"] == "09:00"

    entity_ids = [state.entity_id for state in states.values()]
    mock_create_client.errors["async_get_trips"] = TrekConnectionError("down")
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert [hass.states.get(entity_id).state for entity_id in entity_ids] == [
        STATE_UNAVAILABLE
    ] * 3

    mock_create_client.errors.clear()
    mock_create_client.trips = [PAST, UPCOMING]
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert not trek_states(hass)


async def test_update_before_added(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """A point that is not added yet only keeps the new details."""
    mock_create_client.details[6] = map_detail()
    await setup(hass, mock_config_entry, mock_create_client)
    coordinator = mock_config_entry.runtime_data.coordinator
    points = map_points(coordinator.data, transport=False, ideas=False)
    point = next(iter(points.values()))
    entity = TrekMapPoint(coordinator, "TREK", point)
    entity.async_update_point(replace(point, icon="mdi:star"))
    assert entity.icon == "mdi:star"
