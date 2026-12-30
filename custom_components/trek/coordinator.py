"""Data update coordinator for TREK."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import replace
from datetime import date, datetime, time, timedelta, tzinfo

from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    BucketItem,
    Reservation,
    TravelStats,
    TrekAuthError,
    TrekClient,
    TrekConnectionError,
    TrekError,
    TrekFeatureUnavailableError,
    TrekPermissionError,
    TrekRateLimitError,
    Trip,
    TripDetail,
)
from .const import (
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    OPT_INCLUDE_ARCHIVED,
    OPT_SCAN_INTERVAL,
)
from .data import TimedReservation, TrekConfigEntry, TrekSnapshot, TripStatus
from .issues import async_sync_missing_scopes_issue
from .scopes import Feature, blocked_features, missing_scopes

_LOGGER = logging.getLogger(__name__)

MAX_BACKOFF = timedelta(hours=1)
TRANSPORT_TYPES = frozenset({"flight", "train", "bus", "car", "ferry"})

FEATURE_STATS = "stats"
FEATURE_BUCKET_LIST = "bucket_list"
FEATURE_NOTIFICATIONS = "notifications"
FEATURE_TRIP_DETAILS = "trip_details"
FEATURE_BUDGET = "budget"
FEATURE_PACKING = "packing"
FEATURE_TODOS = "todos"


def classify_trips(
    trips: Iterable[Trip], today: date
) -> tuple[Trip | None, Trip | None]:
    """Return the current and the upcoming trip relative to ``today``."""
    current: Trip | None = None
    upcoming: Trip | None = None
    for trip in trips:
        if trip.start_date is None or trip.end_date is None:
            continue
        if trip.start_date <= today <= trip.end_date:
            if current is None or (trip.start_date, trip.id) > (
                current.start_date,
                current.id,
            ):
                current = trip
        elif trip.start_date > today and (
            upcoming is None
            or (trip.start_date, trip.id) < (upcoming.start_date, upcoming.id)
        ):
            upcoming = trip
    return current, upcoming


def latest_ended_trip(trips: Iterable[Trip], today: date) -> Trip | None:
    """Return the trip that ended most recently before ``today``.

    Like :func:`classify_trips`, trips without both dates are ignored. Ties
    on the end date go to the latest start, then to the highest id.
    """
    ended = (
        trip
        for trip in trips
        if trip.start_date is not None
        and trip.end_date is not None
        and trip.end_date < today
    )
    return max(
        ended,
        key=lambda trip: (trip.end_date, trip.start_date, trip.id),
        default=None,
    )


def last_trip_countries(
    last: Trip | None, stats: TravelStats | None
) -> tuple[str, ...] | None:
    """Return the countries of ``last`` when TREK's statistics name that trip.

    TREK's last trip is the started trip with the latest end date, which can
    still be under way, and it carries no id. Its countries are used only when its
    title and dates are those of our last trip.
    """
    if last is None or stats is None or (named := stats.last_trip) is None:
        return None
    if (named.title, named.start_date, named.end_date) != (
        last.title,
        last.start_date,
        last.end_date,
    ):
        return None
    return named.countries


def _aware(value: datetime, tz: tzinfo) -> datetime:
    """Return a TREK datetime in the Home Assistant time zone.

    Naive values are taken to be local time; aware ones are converted, so
    their ``date()`` is the local day.
    """
    return (
        value.astimezone(tz) if value.tzinfo is not None else value.replace(tzinfo=tz)
    )


def _midnight(day: date, tz: tzinfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=tz)


def timed_reservations(detail: TripDetail, tz: tzinfo) -> list[TimedReservation]:
    """Return the bookings of a trip that have a start time, sorted by start."""
    result: list[TimedReservation] = []
    for reservation in detail.reservations:
        if not isinstance(reservation.start, datetime):
            continue
        end = reservation.end if isinstance(reservation.end, datetime) else None
        result.append(
            TimedReservation(
                reservation=reservation,
                trip=detail.trip,
                start=_aware(reservation.start, tz),
                end=_aware(end, tz) if end is not None else None,
            )
        )
    return sorted(result, key=lambda item: item.start)


def _is_transport(reservation: Reservation) -> bool:
    return reservation.type.lower() in TRANSPORT_TYPES


def timed_departure(detail: TripDetail, tz: tzinfo) -> datetime | None:
    """Return the start of the first timed transport booking on the first day."""
    start_date = detail.trip.start_date
    return next(
        (
            item.start
            for item in timed_reservations(detail, tz)
            if _is_transport(item.reservation) and item.start.date() == start_date
        ),
        None,
    )


def departure_and_return(
    detail: TripDetail, tz: tzinfo
) -> tuple[datetime | None, datetime | None]:
    """Return when the trip starts and ends as aware datetimes.

    Departure is the start of the first timed transport booking on the first
    day; return is the arrival (or start when no arrival is known) of the last
    timed transport booking on the last day. Without such bookings, local
    midnight of the start date and of the day after the end date are used.
    """
    trip = detail.trip
    if trip.start_date is None or trip.end_date is None:
        return None, None
    transport = [
        item
        for item in timed_reservations(detail, tz)
        if _is_transport(item.reservation)
    ]
    last_day = [item for item in transport if item.start.date() == trip.end_date]
    departure = timed_departure(detail, tz) or _midnight(trip.start_date, tz)
    if last_day:
        last = last_day[-1]
        return_ = last.end or last.start
    else:
        return_ = _midnight(trip.end_date + timedelta(days=1), tz)
    return departure, return_


def build_snapshot(
    *,
    now: datetime,
    tz: tzinfo,
    trips: Iterable[Trip],
    current: TripDetail | None,
    upcoming: TripDetail | None,
    stats: TravelStats | None,
    bucket_list: Iterable[BucketItem] | None,
    unread_notifications: int | None,
    unavailable_features: Iterable[str] = (),
    granted_scopes: frozenset[str] | None = None,
    missing_scopes: Iterable[str] = (),
    blocked_features: Iterable[Feature] = (),
) -> TrekSnapshot:
    """Compute the snapshot the entities read from already fetched data."""
    today = now.astimezone(tz).date()
    trips = tuple(trips)
    if current is not None:
        status = TripStatus.TRAVELLING
    elif upcoming is not None:
        status = TripStatus.UPCOMING
    else:
        status = TripStatus.NONE
    focus = current or upcoming
    departure, return_ = (
        departure_and_return(focus, tz) if focus is not None else (None, None)
    )
    reservations = sorted(
        (
            item
            for detail in (current, upcoming)
            if detail is not None
            for item in timed_reservations(detail, tz)
        ),
        key=lambda item: item.start,
    )
    next_reservation = next((item for item in reservations if item.start >= now), None)
    last = latest_ended_trip(trips, today)
    return TrekSnapshot(
        fetched_at=now,
        today=today,
        trips=trips,
        current=current,
        upcoming=upcoming,
        status=status,
        departure=departure,
        return_=return_,
        next_reservation=next_reservation,
        reservations=tuple(reservations),
        stats=stats,
        bucket_list=tuple(bucket_list) if bucket_list is not None else None,
        unread_notifications=unread_notifications,
        unavailable_features=tuple(dict.fromkeys(unavailable_features)),
        granted_scopes=granted_scopes,
        missing_scopes=tuple(missing_scopes),
        blocked_features=frozenset(blocked_features),
        next_departure=(
            timed_departure(upcoming, tz) if upcoming is not None else None
        ),
        last=last,
        last_countries=last_trip_countries(last, stats),
    )


def without_blocked(detail: TripDetail, blocked: frozenset[Feature]) -> TripDetail:
    """Drop the parts of a trip whose scope is missing.

    TREK answers some of them with an empty list rather than leaving them
    out (to-dos without ``todos:read``), which would read as "nothing to do".
    """
    if not blocked:
        return detail
    return replace(
        detail,
        reservations=() if Feature.BOOKINGS in blocked else detail.reservations,
        accommodations=() if Feature.STAYS in blocked else detail.accommodations,
        budget=None if Feature.BUDGET in blocked else detail.budget,
        packing=None if Feature.PACKING in blocked else detail.packing,
        todos=None if Feature.TODOS in blocked else detail.todos,
    )


class TrekCoordinator(DataUpdateCoordinator[TrekSnapshot]):
    """Fetch everything for one TREK account with one bounded set of requests."""

    config_entry: TrekConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: TrekConfigEntry, client: TrekClient
    ) -> None:
        """Initialise the coordinator."""
        self.client = client
        self._interval = timedelta(
            minutes=entry.options.get(OPT_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MINUTES)
        )
        self._include_archived: bool = entry.options.get(OPT_INCLUDE_ARCHIVED, False)
        self._unsub_midnight: CALLBACK_TYPE | None = None
        self._reported_missing: tuple[str, ...] | None = None
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=self._interval,
        )

    @property
    def base_interval(self) -> timedelta:
        """Return the configured polling interval without backoff."""
        return self._interval

    def async_schedule_midnight_refresh(self) -> None:
        """Refresh right after the next local midnight.

        Trip status depends on the date, so it should not wait for the poll
        interval to catch up after midnight.
        """
        if self._unsub_midnight is not None:
            self._unsub_midnight()
        tomorrow = dt_util.now().date() + timedelta(days=1)
        self._unsub_midnight = async_track_point_in_time(
            self.hass,
            self._async_midnight,
            dt_util.start_of_local_day(tomorrow) + timedelta(seconds=1),
        )

    async def _async_midnight(self, _now: datetime) -> None:
        self._unsub_midnight = None
        self.async_schedule_midnight_refresh()
        await self.async_request_refresh()

    async def async_shutdown(self) -> None:
        """Cancel the midnight refresh together with the regular schedule."""
        if self._unsub_midnight is not None:
            self._unsub_midnight()
            self._unsub_midnight = None
        await super().async_shutdown()

    async def _async_update_data(self) -> TrekSnapshot:
        try:
            snapshot = await self._async_fetch()
        except TrekAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except TrekRateLimitError as err:
            backoff = min(
                (self.update_interval or self._interval) * 2,
                max(MAX_BACKOFF, self._interval),
            )
            self.update_interval = backoff
            retry_after = (
                max(err.retry_after, backoff.total_seconds())
                if err.retry_after is not None
                else None
            )
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="rate_limited",
                translation_placeholders={
                    "minutes": str(int(backoff.total_seconds() // 60))
                },
                retry_after=retry_after,
            ) from err
        except TrekConnectionError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from err
        except TrekError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": type(err).__name__},
            ) from err
        if self.update_interval != self._interval:
            self.update_interval = self._interval
        if snapshot.missing_scopes != self._reported_missing:
            async_sync_missing_scopes_issue(
                self.hass, self.config_entry, snapshot.missing_scopes
            )
            self._reported_missing = snapshot.missing_scopes
        return snapshot

    def _blocked(self) -> frozenset[Feature]:
        client = self.client
        return blocked_features(
            client.auth_kind, missing_scopes(client.auth_kind, client.granted_scopes)
        )

    async def _async_fetch(self) -> TrekSnapshot:
        client = self.client
        tz = dt_util.get_default_time_zone()
        now = dt_util.now()
        unavailable: list[str] = []

        trips = await client.async_get_trips(include_archived=self._include_archived)
        if not self._include_archived:
            trips = [trip for trip in trips if not trip.archived]
        current_trip, upcoming_trip = classify_trips(trips, now.date())
        # After the first call, so that a refreshed OAuth token is taken into account.
        blocked = self._blocked()

        details: list[TripDetail | None] = []
        for trip in (current_trip, upcoming_trip):
            if trip is None:
                details.append(None)
                continue
            try:
                detail = await client.async_get_trip_detail(trip.id)
            except (TrekPermissionError, TrekFeatureUnavailableError) as err:
                _LOGGER.debug("Trip details unavailable: %s", err)
                unavailable.append(FEATURE_TRIP_DETAILS)
                detail = TripDetail(trip=trip)
            details.append(without_blocked(detail, blocked))
        current, upcoming = details

        stats: TravelStats | None = None
        if Feature.STATS not in blocked:
            try:
                stats = await client.async_get_stats()
            except (TrekPermissionError, TrekFeatureUnavailableError) as err:
                _LOGGER.debug("Statistics unavailable: %s", err)
                unavailable.append(FEATURE_STATS)

        bucket_list: list[BucketItem] | None = None
        if Feature.BUCKET_LIST not in blocked:
            try:
                bucket_list = await client.async_get_bucket_list()
            except (TrekPermissionError, TrekFeatureUnavailableError) as err:
                _LOGGER.debug("Bucket list unavailable: %s", err)
                unavailable.append(FEATURE_BUCKET_LIST)

        unread: int | None = None
        if client.supports_extras:
            if Feature.NOTIFICATIONS not in blocked:
                try:
                    unread = await client.async_get_unread_notifications()
                except (TrekPermissionError, TrekFeatureUnavailableError) as err:
                    _LOGGER.debug("Notifications unavailable: %s", err)
                    unavailable.append(FEATURE_NOTIFICATIONS)
            if (focus := current or upcoming) is not None:
                for feature, value in (
                    (FEATURE_BUDGET, focus.budget),
                    (FEATURE_PACKING, focus.packing),
                    (FEATURE_TODOS, focus.todos),
                ):
                    if value is None and feature not in blocked:
                        unavailable.append(feature)

        # Again at the end: a refusal during this refresh counts right away.
        granted = client.granted_scopes
        missing = missing_scopes(client.auth_kind, granted)
        return build_snapshot(
            now=now,
            tz=tz,
            trips=trips,
            current=current,
            upcoming=upcoming,
            stats=stats,
            bucket_list=bucket_list,
            unread_notifications=unread,
            unavailable_features=unavailable,
            granted_scopes=granted,
            missing_scopes=missing,
            blocked_features=blocked_features(client.auth_kind, missing),
        )
