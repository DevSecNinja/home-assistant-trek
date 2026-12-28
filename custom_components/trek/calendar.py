"""Calendar for the TREK integration."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import Accommodation, Reservation, Trip, TripDetail
from .data import TrekConfigEntry, TrekSnapshot
from .entity import TrekEntity

PARALLEL_UPDATES = 0

RESERVATION_DEFAULT_DURATION = timedelta(hours=1)
STAY_EVENT_DURATION = timedelta(minutes=30)
ONE_DAY = timedelta(days=1)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrekConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the trips calendar."""
    async_add_entities([TrekCalendar(entry)])


def _local(value: datetime) -> datetime:
    """Return a TREK time in the Home Assistant time zone (naive = wall clock)."""
    if value.tzinfo is not None:
        return dt_util.as_local(value)
    return value.replace(tzinfo=dt_util.get_default_time_zone())


def _trip_event(trip: Trip) -> CalendarEvent | None:
    if trip.start_date is None:
        return None
    end = trip.end_date if trip.end_date and trip.end_date >= trip.start_date else None
    return CalendarEvent(
        start=trip.start_date,
        end=(end or trip.start_date) + ONE_DAY,
        summary=trip.title,
        description=trip.description,
        uid=f"trip-{trip.id}",
    )


def _reservation_event(
    trip: Trip, index: int, res: Reservation
) -> CalendarEvent | None:
    uid = f"res-{trip.id}-{res.id if res.id is not None else index}"
    description = f"Type: {res.type}"
    if res.status:
        description += f"\nStatus: {res.status}"
    start: date | datetime
    end: date | datetime
    if isinstance(res.start, datetime):
        start = _local(res.start)
        end = start + RESERVATION_DEFAULT_DURATION
        if isinstance(res.end, datetime) and _local(res.end) > start:
            end = _local(res.end)
    elif isinstance(res.start, date):
        # Date-only hotel bookings duplicate the stay check-in/check-out events.
        if res.type == "hotel":
            return None
        start = res.start
        last = res.end if isinstance(res.end, date) else None
        if isinstance(last, datetime):
            last = last.date()
        end = (last if last and last >= start else start) + ONE_DAY
    else:
        return None
    return CalendarEvent(
        start=start,
        end=end,
        summary=res.title,
        description=description,
        location=res.location,
        uid=uid,
    )


def _stay_event(
    trip: Trip,
    index: int,
    stay: Accommodation,
    day: date | None,
    at: time | None,
    kind: str,
) -> CalendarEvent | None:
    if day is None:
        return None
    summary = f"{'Check-in' if kind == 'in' else 'Check-out'}: {stay.name}"
    start: date | datetime
    end: date | datetime
    if at is None:
        start, end = day, day + ONE_DAY
    else:
        start = _local(datetime.combine(day, at))
        end = start + STAY_EVENT_DURATION
    return CalendarEvent(
        start=start,
        end=end,
        summary=summary,
        location=stay.address or stay.name,
        uid=f"stay-{trip.id}-{index}-{kind}",
    )


def _detail_events(detail: TripDetail) -> list[CalendarEvent]:
    trip = detail.trip
    events = [
        event
        for index, res in enumerate(detail.reservations)
        if (event := _reservation_event(trip, index, res)) is not None
    ]
    for index, stay in enumerate(detail.accommodations):
        for day, at, kind in (
            (stay.start_date, stay.check_in, "in"),
            (stay.end_date, stay.check_out, "out"),
        ):
            if (event := _stay_event(trip, index, stay, day, at, kind)) is not None:
                events.append(event)
    return events


def build_events(data: TrekSnapshot) -> list[CalendarEvent]:
    """Return all calendar events of a snapshot, sorted by start."""
    events = [event for trip in data.trips if (event := _trip_event(trip))]
    for detail in (data.current, data.upcoming):
        if detail is not None:
            events.extend(_detail_events(detail))
    events.sort(key=lambda event: (event.start_datetime_local, event.uid or ""))
    return events


class TrekCalendar(TrekEntity, CalendarEntity):
    """Trips as all-day events plus the bookings of the current and next trip."""

    _attr_translation_key = "trips"

    def __init__(self, entry: TrekConfigEntry) -> None:
        """Initialise the calendar."""
        super().__init__(entry, "trips")
        self._events_source: TrekSnapshot | None = None
        self._events: list[CalendarEvent] = []

    def _all_events(self) -> list[CalendarEvent]:
        data = self.snapshot
        if data is not self._events_source:
            self._events = build_events(data)
            self._events_source = data
        return self._events

    @property
    def event(self) -> CalendarEvent | None:
        """Return the event in progress, otherwise the next one."""
        now = dt_util.now()
        return next(
            (event for event in self._all_events() if event.end_datetime_local > now),
            None,
        )

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return the events overlapping the requested window."""
        return [
            event
            for event in self._all_events()
            if event.start_datetime_local < end_date
            and event.end_datetime_local > start_date
        ]
