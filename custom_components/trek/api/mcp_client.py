"""TREK client for OAuth access tokens, backed by MCP tools on ``/mcp``."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

import aiohttp

from ._parse import (
    JsonObject,
    as_object,
    count,
    flag,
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
    req_int,
    req_str,
)
from .errors import TrekResponseError
from .mcp import TokenProvider, TrekMcpSession
from .models import (
    Accommodation,
    AuthKind,
    BucketItem,
    Budget,
    ChecklistItem,
    Day,
    Place,
    Reservation,
    ReservationEndpoint,
    TravelStats,
    TrekAccount,
    Trip,
    TripDetail,
)
from .oauth import async_fetch_userinfo
from .server import async_get_server_version


class TrekMcpClient:
    """:class:`~custom_components.trek.api.TrekClient` for OAuth tokens.

    ``url`` is the TREK base URL. One MCP session is reused across calls
    until :meth:`async_close`. ``scopes_provider`` returns the scopes of the
    current token (``None`` when unknown); it is read on every access because
    refreshed tokens may carry other scopes.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        url: str,
        token_provider: TokenProvider,
        auth_kind: AuthKind,
        *,
        scopes_provider: Callable[[], frozenset[str] | None] | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._session = session
        self._base = url.rstrip("/")
        self._token_provider = token_provider
        self._scopes_provider = scopes_provider
        self._auth_kind = auth_kind
        self._timeout = timeout
        self._server_version: str | None = None
        self._mcp = TrekMcpSession(session, self._base, token_provider, timeout=timeout)

    @property
    def auth_kind(self) -> AuthKind:
        return self._auth_kind

    @property
    def supports_extras(self) -> bool:
        return True

    @property
    def supports_transport_points(self) -> bool:
        return True

    @property
    def server_version(self) -> str | None:
        return self._server_version

    @property
    def granted_scopes(self) -> frozenset[str] | None:
        if self._scopes_provider is None:
            return None
        return self._scopes_provider()

    async def async_validate(self) -> TrekAccount:
        """Check the version, identify the account and prove ``/mcp`` works."""
        self._server_version = await async_get_server_version(
            self._session, self._base, request_timeout=self._timeout
        )
        account = await async_fetch_userinfo(
            self._session,
            self._base,
            await self._token_provider(),
            request_timeout=self._timeout,
        )
        await self.async_get_trips()
        return account

    async def async_get_trips(self, *, include_archived: bool = False) -> list[Trip]:
        payload = as_object(
            await self._mcp.call_tool(
                "list_trips", {"include_archived": include_archived}
            ),
            "list_trips",
        )
        trips = [parse_trip(t) for t in objects(payload.get("trips"), "trips")]
        return [t for t in trips if include_archived or not t.archived]

    async def async_get_trip_detail(self, trip_id: int) -> TripDetail:
        data = as_object(
            await self._mcp.call_tool("get_trip_summary", {"tripId": trip_id}),
            "get_trip_summary",
        )
        raw_days = objects(data.get("days"), "days")
        day_dates = {
            day_id: opt_date(d.get("date"))
            for d in raw_days
            if (day_id := opt_int(d.get("id"))) is not None
        }
        return TripDetail(
            trip=parse_trip(as_object(data.get("trip"), "trip")),
            days=tuple(_parse_day(d) for d in raw_days),
            reservations=tuple(
                _parse_reservation(r)
                for r in objects(data.get("reservations"), "reservations")
            ),
            accommodations=tuple(
                _parse_accommodation(a, day_dates)
                for a in objects(data.get("accommodations"), "accommodations")
            ),
            budget=_parse_budget(data.get("budget")),
            packing=_parse_checklist(data.get("packing"), "packing"),
            todos=_parse_checklist(data.get("todos"), "todos"),
        )

    async def async_get_stats(self) -> TravelStats:
        # No ``last_trip``: the atlas ``lastTrip`` carries a single
        # ``countryCode`` (the first place that resolves), and the per-country
        # ``lastVisit`` dates mix in other trips (one ending the same day, or
        # one under way that ends "today"), so neither gives the full list.
        data = as_object(await self._mcp.call_tool("get_atlas_stats"), "atlas")
        if isinstance(travel := data.get("travel"), dict):
            return TravelStats(
                total_trips=count(travel.get("totalTrips")),
                countries=count(travel.get("countries")),
                cities=count(travel.get("cities")),
                places=count(travel.get("totalPlaces")),
                days=count(travel.get("totalDays")),
                distance_km=num(travel.get("totalDistanceKm")),
            )
        stats = as_object(data.get("stats"), "atlas stats")
        totals = as_object(stats.get("stats"), "atlas totals")
        return TravelStats(
            total_trips=count(totals.get("totalTrips")),
            countries=count(totals.get("totalCountries")),
            cities=count(totals.get("totalCities")),
            places=count(totals.get("totalPlaces")),
            days=count(totals.get("totalDays")),
            distance_km=num(totals.get("totalDistanceKm")),
        )

    async def async_get_bucket_list(self) -> list[BucketItem]:
        return parse_bucket_list(await self._mcp.call_tool("list_bucket_list"))

    async def async_get_unread_notifications(self) -> int:
        data = as_object(
            await self._mcp.call_tool("get_unread_notification_count"),
            "notification count",
        )
        return req_int(data, "count")

    async def async_close(self) -> None:
        await self._mcp.close()


def _parse_day(data: JsonObject) -> Day:
    places = []
    for assignment in objects(data.get("assignments"), "assignments"):
        # Stays are reported as accommodations; /api/v1 omits them here too.
        if assignment.get("accommodation_id") is not None:
            continue
        if not isinstance(place := assignment.get("place"), dict):
            continue
        places.append(
            Place(
                name=req_str(place, "name"),
                address=opt_str(place.get("address")),
                latitude=opt_float(place.get("lat")),
                longitude=opt_float(place.get("lng")),
                start_time=opt_time(assignment.get("assignment_time"))
                or opt_time(place.get("place_time")),
                end_time=opt_time(assignment.get("assignment_end_time"))
                or opt_time(place.get("end_time")),
                category=_category(place.get("category")),
            )
        )
    return Day(
        date=opt_date(data.get("date")),
        day_number=req_int(data, "day_number"),
        title=opt_str(data.get("title")),
        places=tuple(places),
    )


def _category(value: Any) -> str | None:
    if isinstance(value, dict):
        return opt_str(value.get("name"))
    return opt_str(value)


def _parse_reservation(data: JsonObject) -> Reservation:
    return Reservation(
        title=req_str(data, "title"),
        type=opt_str(data.get("type")) or "other",
        status=opt_str(data.get("status")),
        location=opt_str(data.get("location")) or opt_str(data.get("place_name")),
        start=opt_date_or_datetime(data.get("reservation_time")),
        end=opt_date_or_datetime(data.get("reservation_end_time")),
        id=opt_int(data.get("id")),
        trip_id=opt_int(data.get("trip_id")),
        endpoints=_parse_endpoints(data.get("endpoints")),
    )


def _parse_endpoints(value: Any) -> tuple[ReservationEndpoint, ...]:
    """Transport endpoints by ``sequence``, skipping rows without a position."""
    endpoints = [
        ReservationEndpoint(
            role=opt_str(e.get("role")) or "stop",
            sequence=opt_int(e.get("sequence")) or 0,
            name=name,
            latitude=lat,
            longitude=lng,
            code=opt_str(e.get("code")),
        )
        for e in (value if isinstance(value, list) else ())
        if isinstance(e, dict)
        and (name := opt_str(e.get("name"))) is not None
        and (lat := opt_float(e.get("lat"))) is not None
        and (lng := opt_float(e.get("lng"))) is not None
    ]
    return tuple(sorted(endpoints, key=lambda e: e.sequence))


def _parse_accommodation(
    data: JsonObject, day_dates: dict[int, date | None]
) -> Accommodation:
    name = opt_str(data.get("place_name")) or opt_str(data.get("reservation_title"))
    if name is None:
        raise TrekResponseError("Accommodation has no name")
    start_day = opt_int(data.get("start_day_id"))
    end_day = opt_int(data.get("end_day_id"))
    return Accommodation(
        name=name,
        address=opt_str(data.get("place_address")),
        start_date=day_dates.get(start_day) if start_day is not None else None,
        end_date=day_dates.get(end_day) if end_day is not None else None,
        check_in=opt_time(data.get("check_in")),
        check_out=opt_time(data.get("check_out")),
        latitude=opt_float(data.get("place_lat")),
        longitude=opt_float(data.get("place_lng")),
    )


def _parse_budget(value: Any) -> Budget | None:
    if not isinstance(value, dict):
        return None
    by_category = value.get("by_category")
    return Budget(
        currency=opt_str(value.get("currency")),
        total=num(value.get("total")),
        by_category={
            str(k): num(v)
            for k, v in (by_category.items() if isinstance(by_category, dict) else ())
        },
        item_count=count(value.get("item_count", value.get("items"))),
        unconverted_count=count(value.get("unconverted_item_ids")),
    )


def _parse_checklist(value: Any, what: str) -> tuple[ChecklistItem, ...] | None:
    """Packing (``{items: [...]}``) or to-dos (a list); ``None`` if absent."""
    if isinstance(value, dict):
        value = value.get("items")
    if not isinstance(value, list):
        return None
    return tuple(
        ChecklistItem(
            id=req_int(item, "id"),
            name=req_str(item, "name"),
            checked=flag(item.get("checked")),
            category=opt_str(item.get("category")),
            due_date=opt_date(item.get("due_date")),
            description=opt_str(item.get("description")),
        )
        for item in objects(value, what)
    )
