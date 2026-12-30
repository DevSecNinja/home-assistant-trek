"""Transport-independent TREK domain model.

Both the REST (API key) and MCP (OAuth) clients map their payloads into these
frozen dataclasses, so the coordinator and entities never see raw JSON.

TREK does not send time zone offsets for dates and times. Every ``datetime``
here is naive local wall-clock time; the Home Assistant layer attaches the
Home Assistant time zone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import StrEnum


class AuthKind(StrEnum):
    """How a client authenticates; decides which transport is used."""

    API_KEY = "api_key"
    OAUTH = "oauth"
    CLIENT_CREDENTIALS = "client_credentials"


@dataclass(frozen=True, slots=True)
class TrekAccount:
    """The TREK user behind the credentials.

    ``unique_id`` is stable for the account on that server and is used as the
    config entry unique ID together with the server URL.
    """

    unique_id: str
    username: str | None = None
    email: str | None = None


@dataclass(frozen=True, slots=True)
class Trip:
    """A trip as listed in TREK."""

    id: int
    title: str
    description: str | None
    start_date: date | None
    end_date: date | None
    currency: str | None
    archived: bool


@dataclass(frozen=True, slots=True)
class Place:
    """A place on a day of the itinerary."""

    name: str
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    start_time: time | None = None
    end_time: time | None = None
    category: str | None = None


@dataclass(frozen=True, slots=True)
class ReservationEndpoint:
    """One end or stop of a transport booking, with coordinates.

    ``role`` is ``from``, ``stop`` or ``to``; ``sequence`` orders the points.
    Only MCP returns these; ``/api/v1`` has no coordinates for bookings.
    """

    role: str
    sequence: int
    name: str
    latitude: float
    longitude: float
    code: str | None = None


@dataclass(frozen=True, slots=True)
class Reservation:
    """A booking (flight, train, hotel, restaurant, event, ...).

    ``start``/``end`` are naive local datetimes for timed bookings, or plain
    dates when TREK only knows the day. ``None`` means unscheduled.
    """

    title: str
    type: str
    status: str | None
    location: str | None
    start: datetime | date | None
    end: datetime | date | None
    id: int | None = None
    trip_id: int | None = None
    endpoints: tuple[ReservationEndpoint, ...] = ()


@dataclass(frozen=True, slots=True)
class Accommodation:
    """A stay with check-in and check-out."""

    name: str
    address: str | None
    start_date: date | None
    end_date: date | None
    check_in: time | None
    check_out: time | None
    latitude: float | None = None
    longitude: float | None = None


@dataclass(frozen=True, slots=True)
class Day:
    """One day of a trip's itinerary."""

    date: date | None
    day_number: int
    title: str | None
    places: tuple[Place, ...] = ()


@dataclass(frozen=True, slots=True)
class ChecklistItem:
    """A packing item or to-do."""

    id: int
    name: str
    checked: bool
    category: str | None = None
    due_date: date | None = None
    description: str | None = None


@dataclass(frozen=True, slots=True)
class Budget:
    """Budget totals of a trip in the trip currency."""

    currency: str | None
    total: float
    by_category: dict[str, float] = field(default_factory=dict)
    item_count: int = 0
    unconverted_count: int = 0


@dataclass(frozen=True, slots=True)
class TripDetail:
    """A trip with its itinerary and, when the transport allows, extras.

    ``reservations`` includes scheduled and unscheduled bookings. The extras
    (``budget``, ``packing``, ``todos``) are ``None`` when the transport or
    TREK configuration cannot provide them, and an empty value when TREK
    reports none. ``unplanned_places`` are the places not assigned to a day;
    only ``/api/v1`` returns them, MCP's trip summary leaves them out.
    """

    trip: Trip
    days: tuple[Day, ...] = ()
    unplanned_places: tuple[Place, ...] = ()
    reservations: tuple[Reservation, ...] = ()
    accommodations: tuple[Accommodation, ...] = ()
    budget: Budget | None = None
    packing: tuple[ChecklistItem, ...] | None = None
    todos: tuple[ChecklistItem, ...] | None = None


@dataclass(frozen=True, slots=True)
class StatsTrip:
    """The last trip as TREK's statistics name it, with its countries.

    TREK has no trip id here, and its last trip is the started trip with the
    latest end date, which can still be under way. ``countries`` are
    upper-case ISO codes, most visited first; empty when none of the trip's
    places has a country.
    """

    title: str
    start_date: date | None
    end_date: date | None
    countries: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TravelStats:
    """Lifetime travel statistics.

    ``last_trip`` is ``None`` when the transport does not name it with its
    countries (MCP).
    """

    total_trips: int
    countries: int
    cities: int
    places: int
    days: int
    distance_km: float
    last_trip: StatsTrip | None = None


@dataclass(frozen=True, slots=True)
class BucketItem:
    """A bucket-list wish."""

    name: str
    country_code: str | None = None
    target: str | None = None
