"""Runtime data shared between the coordinator and the entity platforms."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from .api import (
    BucketItem,
    Reservation,
    TravelStats,
    TrekAccount,
    TrekClient,
    Trip,
    TripDetail,
)
from .scopes import Feature

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .coordinator import TrekCoordinator


class TripStatus(StrEnum):
    """State of the ``trip_status`` sensor."""

    TRAVELLING = "travelling"
    UPCOMING = "upcoming"
    NONE = "none"


@dataclass(frozen=True, slots=True)
class TimedReservation:
    """A booking resolved to aware datetimes in the Home Assistant time zone."""

    reservation: Reservation
    trip: Trip
    start: datetime
    end: datetime | None


@dataclass(frozen=True, slots=True)
class TrekSnapshot:
    """Everything the entities need, computed once per refresh.

    ``current`` is the trip whose dates include today (the most recently
    started one when several overlap). ``upcoming`` is the earliest trip that
    starts after today. ``focus`` is ``current`` or else ``upcoming``.
    ``departure``/``return_`` belong to the focus trip: the first/last timed
    transport booking (flight, train, bus, car, ferry) on its first/last day,
    otherwise local midnight of the start date and of the day after the end
    date. ``next_departure`` is the first timed transport booking on the
    first day of ``upcoming``, also while a current trip is in progress, and
    ``None`` without one (no midnight fallback). ``next_reservation`` is the next
    booking starting at or after the refresh time across the current and
    upcoming trip. ``last`` is the trip that ended most recently before
    today (from the trip list only, so no details). ``last_countries`` are its
    country codes from TREK's statistics, only when they name the same trip
    (see :func:`.coordinator.last_trip_countries`).
    Fields are ``None`` when the data is unavailable, and empty/zero when TREK
    reports nothing. ``missing_scopes`` are the optional scopes the
    credentials lack (see :mod:`.scopes`); data of ``blocked_features`` is
    neither fetched nor shown.
    """

    fetched_at: datetime
    today: date
    trips: tuple[Trip, ...]
    current: TripDetail | None
    upcoming: TripDetail | None
    status: TripStatus
    departure: datetime | None
    return_: datetime | None
    next_reservation: TimedReservation | None
    reservations: tuple[TimedReservation, ...]
    stats: TravelStats | None
    bucket_list: tuple[BucketItem, ...] | None
    unread_notifications: int | None
    unavailable_features: tuple[str, ...] = field(default_factory=tuple)
    granted_scopes: frozenset[str] | None = None
    missing_scopes: tuple[str, ...] = field(default_factory=tuple)
    blocked_features: frozenset[Feature] = field(default_factory=frozenset)
    next_departure: datetime | None = None
    last: Trip | None = None
    last_countries: tuple[str, ...] | None = None

    @property
    def focus(self) -> TripDetail | None:
        """Return the current trip, otherwise the next one."""
        return self.current or self.upcoming


@dataclass(slots=True)
class TrekRuntimeData:
    """Stored on ``ConfigEntry.runtime_data``."""

    client: TrekClient
    coordinator: TrekCoordinator
    account: TrekAccount


type TrekConfigEntry = ConfigEntry[TrekRuntimeData]
