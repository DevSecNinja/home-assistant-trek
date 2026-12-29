"""TREK client for API keys, backed by the public REST API ``/api/v1``."""

from __future__ import annotations

import contextlib
import hashlib
from typing import Any

import aiohttp

from ._parse import (
    JsonObject,
    RawResponse,
    as_object,
    async_request,
    count,
    num,
    objects,
    opt_date,
    opt_date_or_datetime,
    opt_float,
    opt_int,
    opt_str,
    opt_time,
    parse_bucket_list,
    parse_trip,
    raise_for_transient,
    req_int,
    req_str,
)
from .errors import (
    TrekAuthError,
    TrekFeatureUnavailableError,
    TrekNotTrekError,
    TrekPermissionError,
    TrekResponseError,
)
from .models import (
    Accommodation,
    AuthKind,
    BucketItem,
    Day,
    Place,
    Reservation,
    StatsTrip,
    TravelStats,
    TrekAccount,
    Trip,
    TripDetail,
)
from .server import async_get_server_version

# Scopes a TREK API key can hold (``PUBLIC_API_SCOPES`` in TREK 5.3.1).
API_KEY_SCOPES = (
    "trips",
    "days",
    "places",
    "notes",
    "reservations",
    "accommodations",
    "travellers",
    "bucket-list",
    "stats",
)
# Trip sections whose scopes are probed by naming them in ``?include=``.
PROBED_SECTIONS = ("reservations", "accommodations")
# A trip ID no account has; TREK checks named sections before the lookup.
_PROBE_TRIP_ID = 9007199254740991


class TrekRestClient:
    """:class:`~custom_components.trek.api.TrekClient` for TREK API keys.

    ``/api/v1`` has no budget, packing, to-dos or notifications, so the
    extras of :class:`TripDetail` are always ``None``. Its bookings have no
    endpoint coordinates either.

    TREK does not tell a key which scopes it holds. :meth:`async_validate`
    probes the optional ones, and every later 403 naming a ``required_scope``
    is remembered, so :attr:`granted_scopes` is all key scopes minus the
    refused ones.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        url: str,
        api_key: str,
        *,
        timeout: float = 30.0,
    ) -> None:
        self._session = session
        self._base = url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout
        self._server_version: str | None = None
        self._refused: set[str] = set()

    @property
    def auth_kind(self) -> AuthKind:
        return AuthKind.API_KEY

    @property
    def supports_extras(self) -> bool:
        return False

    @property
    def supports_transport_points(self) -> bool:
        return False

    @property
    def server_version(self) -> str | None:
        return self._server_version

    @property
    def granted_scopes(self) -> frozenset[str]:
        return frozenset(API_KEY_SCOPES) - self._refused

    async def async_validate(self) -> TrekAccount:
        """Check that the URL is TREK and the key can read trips and stats.

        API keys are opaque and ``/api/v1`` has no identity endpoint, so the
        account ID is derived from the key itself. The optional scopes are
        probed afterwards; see :meth:`_async_probe_scopes`.
        """
        health = await async_request(
            self._session,
            "GET",
            f"{self._base}/api/health",
            headers={"Accept": "application/json"},
            request_timeout=self._timeout,
        )
        raise_for_transient(health)
        if health.status >= 400:
            raise TrekNotTrekError(f"/api/health returned HTTP {health.status}")
        health.json()
        self._server_version = await async_get_server_version(
            self._session, self._base, request_timeout=self._timeout
        )
        trips = await self._get("trips")
        await self._get("stats")
        await self._async_probe_scopes(trips)
        digest = hashlib.sha256(self._api_key.encode()).hexdigest()[:16]
        return TrekAccount(unique_id=f"api_key:{digest}")

    async def async_get_trips(self, *, include_archived: bool = False) -> list[Trip]:
        payload = as_object(await self._get("trips"), "trips")
        trips = [parse_trip(t) for t in objects(payload.get("trips"), "trips")]
        return [t for t in trips if include_archived or not t.archived]

    async def async_get_trip_detail(self, trip_id: int) -> TripDetail:
        data = as_object(await self._get(f"trips/{trip_id}"), "trip")
        days: list[Day] = []
        reservations: list[Reservation] = []
        for day in objects(data.get("days"), "days"):
            days.append(_parse_day(day))
            reservations.extend(
                _parse_reservation(r)
                for r in objects(day.get("reservations"), "reservations")
            )
        reservations.extend(
            _parse_reservation(r)
            for r in objects(
                data.get("unscheduled_reservations"), "unscheduled_reservations"
            )
        )
        return TripDetail(
            trip=parse_trip(data),
            days=tuple(days),
            unplanned_places=tuple(
                _parse_place(p)
                for p in objects(data.get("unplanned_places"), "unplanned_places")
            ),
            reservations=tuple(reservations),
            accommodations=tuple(
                _parse_accommodation(a)
                for a in objects(data.get("accommodations"), "accommodations")
            ),
        )

    async def async_get_stats(self) -> TravelStats:
        data = as_object(await self._get("stats"), "stats")
        return TravelStats(
            total_trips=count(data.get("total_trips")),
            countries=count(data.get("total_countries")),
            cities=count(data.get("total_cities")),
            places=count(data.get("total_places")),
            days=count(data.get("total_days")),
            distance_km=num(data.get("total_distance_km")),
            last_trip=_parse_stats_trip(data.get("last_trip")),
        )

    async def async_get_bucket_list(self) -> list[BucketItem]:
        """Raises ``TrekPermissionError`` when the key lacks ``bucket-list``."""
        return parse_bucket_list(await self._get("bucket-list"))

    async def async_get_unread_notifications(self) -> int:
        raise TrekFeatureUnavailableError("notifications")

    async def async_close(self) -> None:
        """Nothing to release; the aiohttp session is shared."""

    async def _async_probe_scopes(self, trips: Any) -> None:
        """Find out which optional scopes the key lacks.

        Naming a section in ``?include=`` makes TREK refuse it with a 403 that
        names the first missing scope, before it looks the trip up. Each
        refused section is dropped and the rest asked again, so this takes at
        most one request per section plus one for the bucket list.
        """
        payload = trips if isinstance(trips, dict) else {}
        trip_id = next(
            (
                trip_id
                for trip in objects(payload.get("trips"), "trips")
                if (trip_id := opt_int(trip.get("id"))) is not None
            ),
            _PROBE_TRIP_ID,
        )
        sections = list(PROBED_SECTIONS)
        while sections:
            try:
                await self._get(f"trips/{trip_id}?include={','.join(sections)}")
            except TrekPermissionError as err:
                refused = [s for s in err.missing_scopes if s in sections]
                if not refused:
                    raise
                sections.remove(refused[0])
                continue
            except TrekResponseError:
                pass  # 404: the trip is gone, but the sections were allowed.
            break
        with contextlib.suppress(TrekPermissionError):
            await self._get("bucket-list")

    async def _get(self, path: str) -> Any:
        resp = await async_request(
            self._session,
            "GET",
            f"{self._base}/api/v1/{path}",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Accept": "application/json",
            },
            request_timeout=self._timeout,
        )
        try:
            _raise_for_status(resp)
        except TrekPermissionError as err:
            self._refused.update(err.missing_scopes)
            raise
        return resp.json()


def _raise_for_status(resp: RawResponse) -> None:
    raise_for_transient(resp)
    if resp.status < 400:
        return
    if not resp.is_json:
        raise TrekNotTrekError(f"Unexpected non-JSON HTTP {resp.status} response")
    message = resp.error_field() or f"HTTP {resp.status}"
    if resp.status == 401:
        raise TrekAuthError(message)
    if resp.status == 403:
        scope = resp.error_field("required_scope")
        raise TrekPermissionError(message, (scope,) if scope else ())
    raise TrekResponseError(f"HTTP {resp.status}: {message}")


def _parse_stats_trip(data: Any) -> StatsTrip | None:
    """``last_trip`` of ``/stats``; ``None`` without a title or ``countries``."""
    if not isinstance(data, dict) or not isinstance(title := data.get("title"), str):
        return None
    if not isinstance(countries := data.get("countries"), list):
        return None
    return StatsTrip(
        title=title,
        start_date=opt_date(data.get("start_date")),
        end_date=opt_date(data.get("end_date")),
        countries=tuple(
            dict.fromkeys(
                code.upper() for code in countries if isinstance(code, str) and code
            )
        ),
    )


def _parse_day(data: JsonObject) -> Day:
    return Day(
        date=opt_date(data.get("date")),
        day_number=req_int(data, "day_number"),
        title=opt_str(data.get("title")),
        places=tuple(_parse_place(p) for p in objects(data.get("places"), "places")),
    )


def _parse_place(data: JsonObject) -> Place:
    return Place(
        name=req_str(data, "name"),
        address=opt_str(data.get("address")),
        latitude=opt_float(data.get("lat")),
        longitude=opt_float(data.get("lng")),
        start_time=opt_time(data.get("time")),
        end_time=opt_time(data.get("end_time")),
        category=opt_str(data.get("category")),
    )


def _parse_reservation(data: JsonObject) -> Reservation:
    return Reservation(
        title=req_str(data, "title"),
        type=opt_str(data.get("type")) or "other",
        status=opt_str(data.get("status")),
        location=opt_str(data.get("location")),
        start=opt_date_or_datetime(data.get("time")),
        end=opt_date_or_datetime(data.get("end_time")),
        id=opt_int(data.get("id")),
        trip_id=opt_int(data.get("trip_id")),
    )


def _parse_accommodation(data: JsonObject) -> Accommodation:
    return Accommodation(
        name=req_str(data, "name"),
        address=opt_str(data.get("address")),
        start_date=opt_date(data.get("start_date")),
        end_date=opt_date(data.get("end_date")),
        check_in=opt_time(data.get("check_in")),
        check_out=opt_time(data.get("check_out")),
        latitude=opt_float(data.get("lat")),
        longitude=opt_float(data.get("lng")),
    )
