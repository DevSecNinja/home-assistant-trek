"""Tests for the TREK sensors."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import replace
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.sensor import ATTR_STATE_CLASS
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    Platform,
)
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.trek.api import (
    AuthKind,
    BucketItem,
    StatsTrip,
    TrekAccount,
    TrekConnectionError,
    TrekPermissionError,
)
from custom_components.trek.const import DOMAIN
from custom_components.trek.data import TripStatus
from custom_components.trek.sensor import BUCKET_LIST_MAX_ITEMS

from .common import CURRENT, PAST, STATS, UPCOMING, FakeTrekClient


@pytest.fixture(autouse=True)
def only_sensor_platform() -> Generator[None]:
    """Load only the sensor platform."""
    with patch("custom_components.trek.PLATFORMS", [Platform.SENSOR]):
        yield


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(
        Platform.SENSOR, DOMAIN, f"{entry.entry_id}_{key}"
    )


def _state(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> State:
    entity_id = _entity_id(hass, entry, key)
    assert entity_id is not None, key
    state = hass.states.get(entity_id)
    assert state is not None
    return state


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
@pytest.mark.parametrize(
    "auth_kind", [AuthKind.API_KEY, AuthKind.OAUTH, AuthKind.CLIENT_CREDENTIALS]
)
async def test_snapshot(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Every sensor of each credential type matches the snapshot."""
    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_travelling_values(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Core sensors reflect the seed while a trip is in progress."""
    entry = init_integration
    assert _state(hass, entry, "trip_status").state == "travelling"
    current = _state(hass, entry, "current_trip")
    assert current.state == "Lisbon Winter Break"
    assert current.attributes["trip_id"] == 6
    assert current.attributes["start_date"] == "2026-12-26"
    assert current.attributes["end_date"] == "2026-12-30"
    assert current.attributes["currency"] == "EUR"
    day = _state(hass, entry, "current_trip_day")
    assert day.state == "3"
    assert day.attributes["days_total"] == 5
    assert _state(hass, entry, "next_trip").state == "Tokyo Spring"
    days = _state(hass, entry, "days_until_next_trip")
    assert days.state == "82"
    assert days.attributes[ATTR_UNIT_OF_MEASUREMENT] == "d"
    departure = _state(hass, entry, "trip_departure")
    assert departure.state == "2026-12-26T06:05:00+00:00"
    assert departure.attributes["trip_id"] == 6
    assert _state(hass, entry, "trip_return").state == "2026-12-30T21:00:00+00:00"
    booking = _state(hass, entry, "next_reservation")
    assert booking.state == "Dinner at Ramiro"
    assert booking.attributes == booking.attributes | {
        "type": "restaurant",
        "start": "2026-12-28T19:30:00+01:00",
        "end": None,
        "location": "Av. Almirante Reis 1",
        "status": "pending",
        "trip": "Lisbon Winter Break",
    }
    assert (
        _state(hass, entry, "next_reservation_start").state
        == "2026-12-28T18:30:00+00:00"
    )
    assert _state(hass, entry, "total_trips").state == "3"
    assert _state(hass, entry, "countries_visited").state == "4"
    assert _state(hass, entry, "cities_visited").state == "6"
    assert _state(hass, entry, "places_visited").state == "12"
    assert _state(hass, entry, "days_travelled").state == "25"
    distance = _state(hass, entry, "distance_travelled")
    assert distance.state == "4321.5"
    assert distance.attributes[ATTR_STATE_CLASS] == "total"
    bucket = _state(hass, entry, "bucket_list")
    assert bucket.state == "2"
    assert bucket.attributes["items"] == ["Patagonia", "Kyoto"]


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_disabled_by_default(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    init_integration: MockConfigEntry,
) -> None:
    """Rarely used sensors are registered but disabled until the user enables them."""
    for key in ("cities_visited", "places_visited", "unread_notifications"):
        entity_id = _entity_id(hass, init_integration, key)
        assert entity_id is not None, key
        entry = entity_registry.async_get(entity_id)
        assert entry is not None
        assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION, key
        assert hass.states.get(entity_id) is None, key
    for key in ("countries_visited", "next_reservation_start", "open_todos"):
        entity_id = _entity_id(hass, init_integration, key)
        assert entity_id is not None, key
        assert entity_registry.async_get(entity_id).disabled_by is None, key
        assert hass.states.get(entity_id) is not None, key


async def test_device(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    init_integration: MockConfigEntry,
) -> None:
    """All entities belong to one service device named after the account."""
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, init_integration.entry_id), init_integration.entry_id
    )
    assert device is not None
    assert device.name == "TREK sso-user"
    assert device.manufacturer == "TREK"
    assert device.entry_type is dr.DeviceEntryType.SERVICE
    assert device.configuration_url == "https://trek.example.com"


async def test_device_name_falls_back_to_host(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    fake_client: FakeTrekClient,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """API keys do not reveal a username; the host names the device."""
    fake_client.account = TrekAccount(unique_id="opaque")
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, mock_config_entry.entry_id), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.name == "TREK trek.example.com"


async def test_extras_not_created_with_api_key(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """API keys cannot read budget, packing, to-dos or notifications."""
    for key in (
        "trip_budget",
        "packing_progress",
        "open_todos",
        "unread_notifications",
    ):
        assert _entity_id(hass, init_integration, key) is None


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_extras_values(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """OAuth extras follow the focus trip."""
    entry = init_integration
    budget = _state(hass, entry, "trip_budget")
    assert budget.state == "1234.5"
    assert budget.attributes[ATTR_UNIT_OF_MEASUREMENT] == "EUR"
    # The currency changes with the focus trip, so no statistics are kept.
    assert ATTR_STATE_CLASS not in budget.attributes
    assert budget.attributes["by_category"] == {
        "Transport": 400.0,
        "Accommodation": 834.5,
    }
    assert budget.attributes["unconverted_items"] == 0
    packing = _state(hass, entry, "packing_progress")
    assert packing.state == "67"
    assert packing.attributes["packed"] == 2
    assert packing.attributes["total"] == 3
    assert _state(hass, entry, "open_todos").state == "1"
    assert _state(hass, entry, "unread_notifications").state == "2"

    # The upcoming trip becomes the focus once the current one is gone.
    fake_client.trips = [PAST, UPCOMING]
    await _refresh(hass, entry)
    budget = _state(hass, entry, "trip_budget")
    assert budget.state == "0.0"
    assert budget.attributes[ATTR_UNIT_OF_MEASUREMENT] == "JPY"
    assert _state(hass, entry, "packing_progress").state == "0"
    assert _state(hass, entry, "open_todos").state == "0"

    # Budget without its own currency falls back to the trip currency.
    detail = fake_client.details[7]
    fake_client.details[7] = replace(
        detail, budget=replace(detail.budget, currency=None)
    )
    await _refresh(hass, entry)
    assert (
        _state(hass, entry, "trip_budget").attributes[ATTR_UNIT_OF_MEASUREMENT] == "JPY"
    )

    # Without any trip the extras stay available but unknown.
    fake_client.trips = [PAST]
    await _refresh(hass, entry)
    for key in ("trip_budget", "packing_progress", "open_todos"):
        state = _state(hass, entry, key)
        assert state.state == STATE_UNKNOWN, key
        assert "packed" not in state.attributes
        assert "by_category" not in state.attributes


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_extras_disabled_in_trek(
    hass: HomeAssistant,
    fake_client: FakeTrekClient,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Extras TREK does not provide at the first refresh are not created."""
    fake_client.details[6] = replace(
        fake_client.details[6], budget=None, packing=None, todos=None
    )
    fake_client.errors["async_get_unread_notifications"] = TrekPermissionError(
        "notifications:read"
    )
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    for key in (
        "trip_budget",
        "packing_progress",
        "open_todos",
        "unread_notifications",
    ):
        assert _entity_id(hass, mock_config_entry, key) is None


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_extras_created_without_focus_trip(
    hass: HomeAssistant,
    fake_client: FakeTrekClient,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Without a focus trip at setup the extras are created and fill in later."""
    fake_client.trips = [PAST]
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, mock_config_entry, "trip_budget").state == STATE_UNKNOWN

    fake_client.trips = [PAST, CURRENT]
    await _refresh(hass, mock_config_entry)
    assert _state(hass, mock_config_entry, "trip_budget").state == "1234.5"


async def test_stats_and_bucket_list_missing_scope(
    hass: HomeAssistant,
    fake_client: FakeTrekClient,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Without stats or bucket-list access those sensors are not created."""
    fake_client.errors["async_get_stats"] = TrekPermissionError("stats")
    fake_client.errors["async_get_bucket_list"] = TrekPermissionError("bucket")
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    for key in (
        "total_trips",
        "countries_visited",
        "cities_visited",
        "places_visited",
        "days_travelled",
        "distance_travelled",
        "bucket_list",
    ):
        assert _entity_id(hass, mock_config_entry, key) is None
    assert _state(hass, mock_config_entry, "trip_status").state == "travelling"


async def test_stats_lost_after_setup(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """Stats that disappear later report unknown instead of failing."""
    fake_client.errors["async_get_stats"] = TrekPermissionError("stats")
    fake_client.errors["async_get_bucket_list"] = TrekPermissionError("bucket")
    await _refresh(hass, init_integration)
    assert _state(hass, init_integration, "total_trips").state == STATE_UNKNOWN
    bucket = _state(hass, init_integration, "bucket_list")
    assert bucket.state == STATE_UNKNOWN
    assert "items" not in bucket.attributes


async def test_bucket_list_attribute_is_capped(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """The bucket list attribute keeps at most 50 names."""
    fake_client.bucket_list = [BucketItem(name=f"Wish {n}") for n in range(60)]
    await _refresh(hass, init_integration)
    bucket = _state(hass, init_integration, "bucket_list")
    assert bucket.state == "60"
    assert len(bucket.attributes["items"]) == BUCKET_LIST_MAX_ITEMS


async def test_upcoming_only(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """Without a current trip the upcoming one is the focus."""
    fake_client.trips = [PAST, UPCOMING]
    await _refresh(hass, init_integration)
    entry = init_integration
    assert _state(hass, entry, "trip_status").state == "upcoming"
    current = _state(hass, entry, "current_trip")
    assert current.state == STATE_UNKNOWN
    assert "trip_id" not in current.attributes
    day = _state(hass, entry, "current_trip_day")
    assert day.state == STATE_UNKNOWN
    assert "days_total" not in day.attributes
    assert _state(hass, entry, "next_trip").state == "Tokyo Spring"
    departure = _state(hass, entry, "trip_departure")
    assert departure.state == "2027-03-20T13:30:00+00:00"
    assert departure.attributes["trip_id"] == 7
    # No transport booking on the last day: the day after the end, local time.
    assert _state(hass, entry, "trip_return").state == "2027-03-30T22:00:00+00:00"
    assert _state(hass, entry, "next_reservation").state == "KL861 AMS-HND"


async def test_no_trips(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """Without current or upcoming trips everything is unknown but available."""
    fake_client.trips = [PAST]
    await _refresh(hass, init_integration)
    entry = init_integration
    assert _state(hass, entry, "trip_status").state == "none"
    for key in (
        "current_trip",
        "current_trip_day",
        "next_trip",
        "days_until_next_trip",
        "trip_departure",
        "trip_return",
        "next_reservation",
        "next_reservation_start",
    ):
        state = _state(hass, entry, key)
        assert state.state == STATE_UNKNOWN, key
        assert set(state.attributes) & {"trip_id", "type"} == set(), key
    assert _state(hass, entry, "total_trips").state == "3"


async def test_last_trip(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """The most recently ended trip is shown with the days since its end."""
    last = _state(hass, init_integration, "last_trip")
    assert last.state == "Iceland Ring Road"
    assert last.attributes == last.attributes | {
        "trip_id": 8,
        "start_date": "2026-06-01",
        "end_date": "2026-06-10",
        "currency": "ISK",
    }
    assert "countries" not in last.attributes
    days = _state(hass, init_integration, "days_since_last_trip")
    assert days.state == "201"
    assert days.attributes[ATTR_UNIT_OF_MEASUREMENT] == "d"


async def test_last_trip_countries(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """The countries come from TREK's statistics when they name the same trip."""
    named = StatsTrip(
        title=PAST.title,
        start_date=PAST.start_date,
        end_date=PAST.end_date,
        countries=("IS", "GL"),
    )
    fake_client.stats = replace(STATS, last_trip=named)
    await _refresh(hass, init_integration)
    last = _state(hass, init_integration, "last_trip")
    assert last.attributes["countries"] == ["IS", "GL"]

    fake_client.stats = replace(STATS, last_trip=replace(named, title=CURRENT.title))
    await _refresh(hass, init_integration)
    last = _state(hass, init_integration, "last_trip")
    assert "countries" not in last.attributes
    assert last.attributes["trip_id"] == 8


async def test_without_last_trip(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """Without an ended trip both last-trip sensors are unknown."""
    fake_client.trips = [CURRENT, UPCOMING]
    await _refresh(hass, init_integration)
    last = _state(hass, init_integration, "last_trip")
    assert last.state == STATE_UNKNOWN
    assert "trip_id" not in last.attributes
    assert _state(hass, init_integration, "days_since_last_trip").state == (
        STATE_UNKNOWN
    )


@pytest.mark.usefixtures("mock_create_client")
async def test_days_since_last_trip_at_midnight(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The day counter moves on right after local midnight, without polling."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, pref_disable_polling=True)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, mock_config_entry, "days_since_last_trip").state == "201"

    freezer.move_to("2026-12-28 22:59:00+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _state(hass, mock_config_entry, "days_since_last_trip").state == "201"

    freezer.move_to("2026-12-28 23:00:02+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _state(hass, mock_config_entry, "days_since_last_trip").state == "202"


async def test_trip_without_start_date(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """Day counters stay unknown when a trip has no dates."""
    coordinator = init_integration.runtime_data.coordinator
    snapshot = coordinator.data
    undated = replace(CURRENT, start_date=None, end_date=None)
    coordinator.async_set_updated_data(
        replace(
            snapshot,
            current=replace(snapshot.current, trip=undated),
            upcoming=replace(
                snapshot.upcoming, trip=replace(UPCOMING, start_date=None)
            ),
            last=replace(PAST, end_date=None),
            status=TripStatus.TRAVELLING,
        )
    )
    await hass.async_block_till_done()
    assert _state(hass, init_integration, "current_trip_day").state == STATE_UNKNOWN
    assert (
        "days_total"
        not in _state(hass, init_integration, "current_trip_day").attributes
    )
    assert _state(hass, init_integration, "days_until_next_trip").state == STATE_UNKNOWN
    assert _state(hass, init_integration, "days_since_last_trip").state == (
        STATE_UNKNOWN
    )
    current = _state(hass, init_integration, "current_trip")
    assert current.attributes["start_date"] is None


async def test_unavailable_when_refresh_fails(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """A failed refresh makes the sensors unavailable until the next success."""
    fake_client.errors["async_get_trips"] = TrekConnectionError("down")
    await _refresh(hass, init_integration)
    assert _state(hass, init_integration, "trip_status").state == STATE_UNAVAILABLE
    assert _state(hass, init_integration, "total_trips").state == STATE_UNAVAILABLE

    del fake_client.errors["async_get_trips"]
    await _refresh(hass, init_integration)
    assert _state(hass, init_integration, "trip_status").state == "travelling"
