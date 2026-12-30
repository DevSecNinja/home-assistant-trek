"""Tests for the TREK coordinator and snapshot computation."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.trek.api import (
    AuthKind,
    Reservation,
    StatsTrip,
    TrekAuthError,
    TrekConnectionError,
    TrekFeatureUnavailableError,
    TrekPermissionError,
    TrekRateLimitError,
    TrekResponseError,
    Trip,
    TripDetail,
)
from custom_components.trek.const import OPT_INCLUDE_ARCHIVED, OPT_SCAN_INTERVAL
from custom_components.trek.coordinator import (
    build_snapshot,
    classify_trips,
    departure_and_return,
    last_trip_countries,
    latest_ended_trip,
    timed_departure,
)
from custom_components.trek.data import TripStatus

from .common import (
    ARCHIVED,
    CURRENT,
    PAST,
    STATS,
    TIME_ZONE,
    TODAY,
    UPCOMING,
    FakeTrekClient,
    current_detail,
)

TZ = ZoneInfo(TIME_ZONE)
ENDED_ARCHIVED = replace(
    ARCHIVED, start_date=date(2026, 11, 1), end_date=date(2026, 11, 3)
)


def _trip(trip_id: int, start: date | None, end: date | None) -> Trip:
    return Trip(
        id=trip_id,
        title=f"Trip {trip_id}",
        description=None,
        start_date=start,
        end_date=end,
        currency=None,
        archived=False,
    )


def _flight(start: datetime, end: datetime | None = None) -> Reservation:
    return Reservation(
        title="Flight",
        type="Flight",
        status=None,
        location=None,
        start=start,
        end=end,
    )


def test_classify_trips_picks_latest_current_and_earliest_upcoming() -> None:
    """Overlapping trips resolve to the latest start, ties to the id."""
    trips = [
        _trip(1, date(2026, 12, 20), date(2026, 12, 31)),
        _trip(3, date(2026, 12, 27), date(2026, 12, 29)),
        _trip(2, date(2026, 12, 27), date(2026, 12, 28)),
        _trip(4, date(2027, 2, 1), date(2027, 2, 5)),
        _trip(6, date(2027, 1, 10), date(2027, 1, 12)),
        _trip(5, date(2027, 1, 10), date(2027, 1, 11)),
        _trip(7, None, None),
        _trip(8, date(2026, 1, 1), date(2026, 1, 2)),
    ]
    current, upcoming = classify_trips(trips, TODAY)
    assert current is not None and current.id == 3
    assert upcoming is not None and upcoming.id == 5
    assert classify_trips([_trip(7, None, None)], TODAY) == (None, None)


def test_latest_ended_trip() -> None:
    """The latest end before today wins, ties go to the latest start, then id."""
    trips = [
        _trip(1, date(2026, 11, 1), date(2026, 12, 20)),
        _trip(2, date(2026, 12, 10), date(2026, 12, 20)),
        _trip(3, date(2026, 12, 10), date(2026, 12, 20)),
        _trip(4, date(2026, 6, 1), date(2026, 6, 10)),
        _trip(5, date(2026, 12, 25), date(2026, 12, 28)),
        _trip(6, date(2027, 1, 1), date(2027, 1, 2)),
        _trip(7, None, date(2026, 12, 27)),
    ]
    last = latest_ended_trip(trips, TODAY)
    assert last is not None and last.id == 3
    assert latest_ended_trip(trips[4:], TODAY) is None
    assert latest_ended_trip([], TODAY) is None


def _named(**changes: object) -> StatsTrip:
    named = StatsTrip(
        title=PAST.title,
        start_date=PAST.start_date,
        end_date=PAST.end_date,
        countries=("IS", "GL"),
    )
    return replace(named, **changes)


@pytest.mark.parametrize(
    ("last", "named", "expected"),
    [
        (PAST, _named(), ("IS", "GL")),
        (PAST, _named(countries=()), ()),
        (PAST, _named(title=CURRENT.title), None),
        (PAST, _named(start_date=date(2026, 6, 2)), None),
        (PAST, _named(end_date=None), None),
        (PAST, None, None),
        (None, _named(), None),
    ],
)
def test_last_trip_countries(
    last: Trip | None, named: StatsTrip | None, expected: tuple[str, ...] | None
) -> None:
    """TREK's countries count only when its last trip is ours."""
    stats = replace(STATS, last_trip=named)
    assert last_trip_countries(last, stats) == expected
    assert last_trip_countries(last, None) is None


def test_departure_and_return_from_transport() -> None:
    """Flights on the first and last day define departure and return."""
    departure, return_ = departure_and_return(current_detail(), TZ)
    assert departure == datetime(2026, 12, 26, 7, 5, tzinfo=TZ)
    assert return_ == datetime(2026, 12, 30, 22, 0, tzinfo=TZ)


def test_departure_and_return_converts_aware_times() -> None:
    """Aware booking times are matched to trip days in the local time zone."""
    trip = _trip(1, date(2027, 1, 10), date(2027, 1, 12))
    detail = TripDetail(
        trip=trip,
        reservations=(
            # 23:30 UTC is already the next day in Europe/Amsterdam.
            _flight(datetime(2027, 1, 9, 23, 30, tzinfo=UTC)),
            _flight(datetime(2027, 1, 11, 23, 30, tzinfo=UTC)),
        ),
    )
    departure, return_ = departure_and_return(detail, TZ)
    assert departure == datetime(2027, 1, 10, 0, 30, tzinfo=TZ)
    assert departure.tzinfo is TZ
    assert return_ == datetime(2027, 1, 12, 0, 30, tzinfo=TZ)


def test_departure_and_return_fallbacks() -> None:
    """Without transport, midnight of the start and after the end are used."""
    trip = _trip(1, date(2027, 1, 10), date(2027, 1, 12))
    assert departure_and_return(TripDetail(trip=trip), TZ) == (
        datetime(2027, 1, 10, tzinfo=TZ),
        datetime(2027, 1, 13, tzinfo=TZ),
    )
    detail = TripDetail(
        trip=trip,
        reservations=(_flight(datetime(2027, 1, 12, 20, 0)),),
    )
    assert departure_and_return(detail, TZ)[1] == datetime(2027, 1, 12, 20, tzinfo=TZ)
    assert departure_and_return(TripDetail(trip=_trip(2, None, None)), TZ) == (
        None,
        None,
    )


def test_timed_departure_has_no_fallback() -> None:
    """Only a booking gives a departure time, also one at midnight."""
    trip = _trip(1, date(2027, 1, 10), date(2027, 1, 12))
    assert timed_departure(TripDetail(trip=trip), TZ) is None
    midnight = TripDetail(
        trip=trip, reservations=(_flight(datetime(2027, 1, 10, 0, 0)),)
    )
    assert timed_departure(midnight, TZ) == datetime(2027, 1, 10, tzinfo=TZ)


def test_build_snapshot_without_trips() -> None:
    """No trips means status none and no derived times."""
    now = datetime(2026, 12, 28, 10, tzinfo=TZ)
    snapshot = build_snapshot(
        now=now,
        tz=TZ,
        trips=[],
        current=None,
        upcoming=None,
        stats=None,
        bucket_list=None,
        unread_notifications=None,
        unavailable_features=["stats", "stats"],
    )
    assert snapshot.status is TripStatus.NONE
    assert snapshot.last is None
    assert snapshot.departure is None
    assert snapshot.return_ is None
    assert snapshot.next_reservation is None
    assert snapshot.bucket_list is None
    assert snapshot.unavailable_features == ("stats",)


def test_build_snapshot_upcoming_only() -> None:
    """An upcoming trip alone gives status upcoming."""
    snapshot = build_snapshot(
        now=datetime(2026, 12, 28, 10, tzinfo=TZ),
        tz=TZ,
        trips=[UPCOMING],
        current=None,
        upcoming=TripDetail(trip=UPCOMING),
        stats=None,
        bucket_list=[],
        unread_notifications=0,
    )
    assert snapshot.status is TripStatus.UPCOMING
    assert snapshot.departure == datetime(2027, 3, 20, tzinfo=TZ)
    assert snapshot.bucket_list == ()


async def test_snapshot_from_api_key_client(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """API key entries skip notifications and archived trips."""
    snapshot = init_integration.runtime_data.coordinator.data
    assert snapshot.status is TripStatus.TRAVELLING
    assert snapshot.current is not None and snapshot.current.trip == CURRENT
    assert snapshot.upcoming is not None and snapshot.upcoming.trip == UPCOMING
    assert ARCHIVED not in snapshot.trips
    assert snapshot.last == PAST
    assert snapshot.last_countries is None
    assert snapshot.next_reservation is not None
    assert snapshot.next_reservation.reservation.title == "Dinner at Ramiro"
    assert snapshot.unread_notifications is None
    assert snapshot.unavailable_features == ()
    assert "async_get_unread_notifications" not in mock_create_client.calls


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_snapshot_with_extras(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """OAuth entries read notifications and archived trips when enabled."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry, options={OPT_INCLUDE_ARCHIVED: True}
    )
    mock_create_client.details[6] = replace(
        mock_create_client.details[6], budget=None, todos=None
    )
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    snapshot = mock_config_entry.runtime_data.coordinator.data
    assert ARCHIVED in snapshot.trips
    assert snapshot.unread_notifications == 2
    assert snapshot.unavailable_features == ("budget", "todos")


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_unavailable_features(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Optional data that TREK refuses is recorded instead of failing."""
    mock_create_client.errors = {
        "async_get_trip_detail": TrekPermissionError("trips:read"),
        "async_get_stats": TrekPermissionError("atlas:read"),
        "async_get_bucket_list": TrekFeatureUnavailableError("bucket"),
        "async_get_unread_notifications": TrekFeatureUnavailableError("n"),
    }
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    snapshot = mock_config_entry.runtime_data.coordinator.data
    assert snapshot.current == TripDetail(trip=CURRENT)
    assert snapshot.stats is None
    assert snapshot.bucket_list is None
    assert snapshot.unread_notifications is None
    assert snapshot.unavailable_features == (
        "trip_details",
        "stats",
        "bucket_list",
        "notifications",
        "budget",
        "packing",
        "todos",
    )


@pytest.mark.parametrize(
    ("include_archived", "expected"), [(False, PAST), (True, ENDED_ARCHIVED)]
)
async def test_last_trip_archived(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    include_archived: bool,
    expected: Trip,
) -> None:
    """An archived trip is only the last trip when archived trips are included."""
    mock_create_client.trips = [PAST, ENDED_ARCHIVED]
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry, options={OPT_INCLUDE_ARCHIVED: include_archived}
    )
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert mock_config_entry.runtime_data.coordinator.data.last == expected


async def test_no_current_or_upcoming_trip(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Only past trips give status none."""
    coordinator = init_integration.runtime_data.coordinator
    mock_create_client.trips = [PAST]
    await coordinator.async_refresh()
    assert coordinator.data.status is TripStatus.NONE
    assert coordinator.data.current is None


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (TrekConnectionError("boom"), "cannot_connect"),
        (TrekResponseError("bad"), "update_failed"),
    ],
)
async def test_update_errors(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    error: Exception,
    key: str,
) -> None:
    """Transport errors become translated update failures."""
    coordinator = init_integration.runtime_data.coordinator
    mock_create_client.errors["async_get_trips"] = error
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert isinstance(coordinator.last_exception, UpdateFailed)
    assert coordinator.last_exception.translation_key == key


async def test_auth_error_starts_reauth(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Rejected credentials start a reauthentication flow."""
    coordinator = init_integration.runtime_data.coordinator
    mock_create_client.errors["async_get_trips"] = TrekAuthError("nope")
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_rate_limit_backoff(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Rate limiting doubles the interval up to an hour and recovers."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry, options={OPT_SCAN_INTERVAL: 20}
    )
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    coordinator = mock_config_entry.runtime_data.coordinator
    assert coordinator.base_interval == timedelta(minutes=20)

    mock_create_client.errors["async_get_trips"] = TrekRateLimitError("slow", 30)
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=40)
    assert isinstance(coordinator.last_exception, UpdateFailed)
    assert coordinator.last_exception.translation_key == "rate_limited"
    assert coordinator.last_exception.translation_placeholders == {"minutes": "40"}

    mock_create_client.errors["async_get_trips"] = TrekRateLimitError("slow")
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(hours=1)
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(hours=1)

    mock_create_client.errors.clear()
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.update_interval == timedelta(minutes=20)


async def test_midnight_refresh(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A refresh runs right after local midnight and is rescheduled."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, pref_disable_polling=True)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    mock_create_client.calls.clear()

    freezer.move_to("2026-12-28 22:59:00+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_create_client.calls == []

    freezer.move_to("2026-12-28 23:00:02+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_create_client.calls.count("async_get_trips") == 1

    freezer.move_to("2026-12-29 23:00:02+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_create_client.calls.count("async_get_trips") == 2

    coordinator = mock_config_entry.runtime_data.coordinator
    coordinator.async_schedule_midnight_refresh()
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    mock_create_client.calls.clear()
    freezer.move_to("2026-12-30 23:00:02+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_create_client.calls == []
