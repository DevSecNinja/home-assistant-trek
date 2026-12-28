"""Tests for the TREK calendar."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import replace
from datetime import UTC, date, datetime, time
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.components.calendar import DOMAIN as CALENDAR_DOMAIN
from homeassistant.components.calendar.const import DATA_COMPONENT
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.trek.api import (
    Accommodation,
    Reservation,
    TrekConnectionError,
)
from custom_components.trek.const import DOMAIN

from .common import CURRENT, PAST, UPCOMING, FakeTrekClient


@pytest.fixture(autouse=True)
def only_calendar_platform() -> Generator[None]:
    """Load only the calendar platform."""
    with patch("custom_components.trek.PLATFORMS", [Platform.CALENDAR]):
        yield


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        Platform.CALENDAR, DOMAIN, f"{entry.entry_id}_trips"
    )
    assert entity_id is not None
    return entity_id


async def _get_events(
    hass: HomeAssistant, entity_id: str, start: str, end: str
) -> list[dict[str, Any]]:
    response = await hass.services.async_call(
        CALENDAR_DOMAIN,
        "get_events",
        {"entity_id": entity_id, "start_date_time": start, "end_date_time": end},
        blocking=True,
        return_response=True,
    )
    assert response is not None
    events: list[dict[str, Any]] = response[entity_id]["events"]  # type: ignore[index,assignment]
    return events


async def _uids(hass: HomeAssistant, entity_id: str) -> list[str | None]:
    entity = hass.data[DATA_COMPONENT].get_entity(entity_id)
    assert entity is not None
    events = await entity.async_get_events(
        hass,
        datetime.fromisoformat("2026-01-01T00:00:00+01:00"),
        datetime.fromisoformat("2028-01-01T00:00:00+01:00"),
    )
    return [event.uid for event in events]


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_snapshot(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """The calendar entity matches the snapshot."""
    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


async def test_events(
    hass: HomeAssistant,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Trips, bookings and stays appear with the documented shape."""
    entity_id = _entity_id(hass, init_integration)
    events = await _get_events(
        hass, entity_id, "2026-01-01T00:00:00+01:00", "2028-01-01T00:00:00+01:00"
    )
    assert events == snapshot
    by_summary = {event["summary"]: event for event in events}
    # Archived trips are not listed and date-only hotel bookings are skipped.
    assert "Archived Weekend" not in by_summary
    assert len(events) == 9

    lisbon = by_summary["Lisbon Winter Break"]
    assert lisbon["start"] == "2026-12-26"
    assert lisbon["end"] == "2026-12-31"
    assert lisbon["description"] == "City trip"

    flight = by_summary["KL1691 AMS-LIS"]
    assert flight["start"] == "2026-12-26T07:05:00+01:00"
    assert flight["end"] == "2026-12-26T09:00:00+01:00"
    assert flight["location"] == "Schiphol"
    assert flight["description"] == "Type: flight\nStatus: confirmed"

    dinner = by_summary["Dinner at Ramiro"]
    assert dinner["start"] == "2026-12-28T19:30:00+01:00"
    assert dinner["end"] == "2026-12-28T20:30:00+01:00"

    check_in = by_summary["Check-in: Hotel Avenida"]
    assert check_in["start"] == "2026-12-26T15:00:00+01:00"
    assert check_in["end"] == "2026-12-26T15:30:00+01:00"
    assert check_in["location"] == "Av. da Liberdade 1"
    check_out = by_summary["Check-out: Hotel Avenida"]
    assert check_out["start"] == "2026-12-30T11:00:00+01:00"

    assert await _uids(hass, entity_id) == [
        "trip-8",
        "trip-6",
        "res-6-11",
        "stay-6-0-in",
        "res-6-13",
        "stay-6-0-out",
        "res-6-14",
        "trip-7",
        "res-7-21",
    ]


async def test_events_window(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Only events overlapping the requested window are returned."""
    entity_id = _entity_id(hass, init_integration)
    events = await _get_events(
        hass, entity_id, "2026-12-28T00:00:00+01:00", "2026-12-29T00:00:00+01:00"
    )
    assert [event["summary"] for event in events] == [
        "Lisbon Winter Break",
        "Dinner at Ramiro",
    ]


async def test_state_is_current_event(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """The state reflects the event in progress or the next one."""
    entity_id = _entity_id(hass, init_integration)
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_ON
    assert state.attributes["message"] == "Lisbon Winter Break"
    assert state.attributes["all_day"] is True

    fake_client.trips = [PAST, UPCOMING]
    await _refresh(hass, init_integration)
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_OFF
    assert state.attributes["message"] == "Tokyo Spring"

    fake_client.trips = [PAST]
    await _refresh(hass, init_integration)
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_OFF
    assert "message" not in state.attributes

    fake_client.errors["async_get_trips"] = TrekConnectionError("down")
    await _refresh(hass, init_integration)
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_UNAVAILABLE


async def test_edge_cases(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """Undated, date-only and inconsistent data map to sensible events."""
    undated = replace(PAST, id=10, title="Someday", start_date=None, end_date=None)
    open_ended = replace(PAST, id=11, title="One day", end_date=None)
    fake_client.trips = [undated, open_ended, CURRENT]
    detail = fake_client.details[6]
    fake_client.details[6] = replace(
        detail,
        reservations=(
            Reservation(
                title="Museum",
                type="event",
                status=None,
                location=None,
                start=date(2026, 12, 29),
                end=None,
            ),
            Reservation(
                title="Car rental",
                type="car",
                status="confirmed",
                location=None,
                start=date(2026, 12, 27),
                end=datetime(2026, 12, 29, 10, 0),
            ),
            Reservation(
                title="Tour",
                type="tour",
                status=None,
                location=None,
                start=datetime(2026, 12, 29, 9, 0),
                end=datetime(2026, 12, 29, 8, 0),
            ),
            Reservation(
                title="Webinar",
                type="event",
                status=None,
                location=None,
                start=datetime(2026, 12, 29, 12, 0, tzinfo=UTC),
                end=None,
            ),
            Reservation(
                title="Unscheduled",
                type="event",
                status=None,
                location=None,
                start=None,
                end=None,
            ),
        ),
        accommodations=(
            Accommodation(
                name="Guesthouse",
                address=None,
                start_date=date(2026, 12, 27),
                end_date=None,
                check_in=None,
                check_out=None,
            ),
        ),
    )
    await _refresh(hass, init_integration)
    entity_id = _entity_id(hass, init_integration)
    events = await _get_events(
        hass, entity_id, "2026-01-01T00:00:00+01:00", "2028-01-01T00:00:00+01:00"
    )
    by_summary = {event["summary"]: event for event in events}
    assert "Someday" not in by_summary
    assert "Unscheduled" not in by_summary
    assert by_summary["One day"]["start"] == "2026-06-01"
    assert by_summary["One day"]["end"] == "2026-06-02"
    assert by_summary["Museum"]["start"] == "2026-12-29"
    assert by_summary["Museum"]["end"] == "2026-12-30"
    assert by_summary["Museum"]["description"] == "Type: event"
    assert by_summary["Car rental"]["start"] == "2026-12-27"
    assert by_summary["Car rental"]["end"] == "2026-12-30"
    assert by_summary["Tour"]["end"] == "2026-12-29T10:00:00+01:00"
    assert by_summary["Webinar"]["start"] == "2026-12-29T13:00:00+01:00"
    stay = by_summary["Check-in: Guesthouse"]
    assert stay["start"] == "2026-12-27"
    assert stay["end"] == "2026-12-28"
    assert stay["location"] == "Guesthouse"
    assert "Check-out: Guesthouse" not in by_summary
    assert "res-6-0" in await _uids(hass, entity_id)


async def test_time_of_day_check_in_uses_local_zone(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """Stay times are wall-clock times in the Home Assistant time zone."""
    detail = fake_client.details[6]
    fake_client.details[6] = replace(
        detail,
        accommodations=(
            replace(detail.accommodations[0], check_in=time(14, 0), check_out=None),
        ),
    )
    await _refresh(hass, init_integration)
    events = await _get_events(
        hass,
        _entity_id(hass, init_integration),
        "2026-12-26T00:00:00+01:00",
        "2026-12-31T00:00:00+01:00",
    )
    by_summary = {event["summary"]: event for event in events}
    assert by_summary["Check-in: Hotel Avenida"]["start"] == (
        "2026-12-26T14:00:00+01:00"
    )
    assert by_summary["Check-out: Hotel Avenida"]["start"] == "2026-12-30"
