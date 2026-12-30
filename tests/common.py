"""Builders and a fake client shared by the offline tests.

The seed mirrors ``tests/e2e/seed.py`` loosely: one past, one current and one
upcoming trip relative to ``NOW`` (2026-12-28 10:00 Europe/Amsterdam).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, time
from typing import Any

from custom_components.trek.api import (
    Accommodation,
    AuthKind,
    BucketItem,
    Budget,
    ChecklistItem,
    Day,
    Place,
    Reservation,
    TravelStats,
    TrekAccount,
    TrekFeatureUnavailableError,
    Trip,
    TripDetail,
)
from custom_components.trek.const import OAUTH_SCOPES

TIME_ZONE = "Europe/Amsterdam"
NOW = "2026-12-28 09:00:00+00:00"  # 10:00 local
TODAY = date(2026, 12, 28)
URL = "https://trek.example.com"
API_KEY = "trek_" + "0123456789abcdef" * 3

PAST = Trip(
    id=8,
    title="Iceland Ring Road",
    description="Past trip",
    start_date=date(2026, 6, 1),
    end_date=date(2026, 6, 10),
    currency="ISK",
    archived=False,
)
CURRENT = Trip(
    id=6,
    title="Lisbon Winter Break",
    description="City trip",
    start_date=date(2026, 12, 26),
    end_date=date(2026, 12, 30),
    currency="EUR",
    archived=False,
)
UPCOMING = Trip(
    id=7,
    title="Tokyo Spring",
    description=None,
    start_date=date(2027, 3, 20),
    end_date=date(2027, 3, 30),
    currency="JPY",
    archived=False,
)
ARCHIVED = Trip(
    id=9,
    title="Archived Weekend",
    description=None,
    start_date=date(2027, 1, 5),
    end_date=date(2027, 1, 6),
    currency="EUR",
    archived=True,
)


def checklist(*items: tuple[str, bool]) -> tuple[ChecklistItem, ...]:
    """Build checklist items with ids starting at 1."""
    return tuple(
        ChecklistItem(id=i, name=name, checked=checked)
        for i, (name, checked) in enumerate(items, start=1)
    )


def current_detail(*, extras: bool = True) -> TripDetail:
    """The trip in progress, optionally with OAuth-only extras."""
    detail = TripDetail(
        trip=CURRENT,
        days=tuple(
            Day(
                date=date(2026, 12, 26 + n),
                day_number=n + 1,
                title=f"Day {n + 1}",
                places=(Place(name="Belem Tower", start_time=time(10, 0)),)
                if n == 2
                else (),
            )
            for n in range(5)
        ),
        reservations=(
            Reservation(
                title="KL1691 AMS-LIS",
                type="flight",
                status="confirmed",
                location="Schiphol",
                start=datetime(2026, 12, 26, 7, 5),
                end=datetime(2026, 12, 26, 9, 0),
                id=11,
                trip_id=6,
            ),
            Reservation(
                title="Hotel Avenida",
                type="hotel",
                status="confirmed",
                location="Lisbon",
                start=date(2026, 12, 26),
                end=date(2026, 12, 30),
                id=12,
                trip_id=6,
            ),
            Reservation(
                title="Dinner at Ramiro",
                type="restaurant",
                status="pending",
                location="Av. Almirante Reis 1",
                start=datetime(2026, 12, 28, 19, 30),
                end=None,
                id=13,
                trip_id=6,
            ),
            Reservation(
                title="TP662 LIS-AMS",
                type="flight",
                status="confirmed",
                location="Lisbon Airport",
                start=datetime(2026, 12, 30, 18, 15),
                end=datetime(2026, 12, 30, 22, 0),
                id=14,
                trip_id=6,
            ),
        ),
        accommodations=(
            Accommodation(
                name="Hotel Avenida",
                address="Av. da Liberdade 1",
                start_date=date(2026, 12, 26),
                end_date=date(2026, 12, 30),
                check_in=time(15, 0),
                check_out=time(11, 0),
            ),
        ),
    )
    if not extras:
        return detail
    return replace(
        detail,
        budget=Budget(
            currency="EUR",
            total=1234.5,
            by_category={"Transport": 400.0, "Accommodation": 834.5},
            item_count=3,
            unconverted_count=0,
        ),
        packing=checklist(("Passport", True), ("Charger", True), ("Umbrella", False)),
        todos=checklist(("Book museum", False), ("Check in online", True)),
    )


def upcoming_detail(*, extras: bool = True) -> TripDetail:
    """The next trip."""
    detail = TripDetail(
        trip=UPCOMING,
        reservations=(
            Reservation(
                title="KL861 AMS-HND",
                type="flight",
                status="confirmed",
                location="Schiphol",
                start=datetime(2027, 3, 20, 14, 30),
                end=datetime(2027, 3, 21, 9, 0),
                id=21,
                trip_id=7,
            ),
        ),
    )
    if not extras:
        return detail
    return replace(
        detail,
        budget=Budget(currency="JPY", total=0.0),
        packing=(),
        todos=(),
    )


STATS = TravelStats(
    total_trips=3, countries=4, cities=6, places=12, days=25, distance_km=4321.5
)
BUCKET = (
    BucketItem(name="Patagonia", country_code="AR", target="2028-01"),
    BucketItem(name="Kyoto", country_code="JP"),
)


class FakeTrekClient:
    """In-memory :class:`TrekClient` whose return values tests can mutate.

    Set an attribute in ``errors`` (method name -> exception) to make that
    call raise.
    """

    def __init__(self, auth_kind: AuthKind = AuthKind.API_KEY) -> None:
        self._auth_kind = auth_kind
        extras = auth_kind is not AuthKind.API_KEY
        self.account = TrekAccount(
            unique_id="2", username="sso-user", email="user@example.com"
        )
        self.trips: list[Trip] = [PAST, CURRENT, UPCOMING, ARCHIVED]
        self.details: dict[int, TripDetail] = {
            6: current_detail(extras=extras),
            7: upcoming_detail(extras=extras),
        }
        self.stats = STATS
        self.bucket_list = list(BUCKET)
        self.unread = 2
        self.errors: dict[str, Exception] = {}
        self.calls: list[str] = []
        self.closed = False
        self.server_version: str | None = "5.3.1"
        # ``None``: every scope is granted.
        self.granted_scopes: frozenset[str] | None = None

    def _check(self, name: str) -> None:
        self.calls.append(name)
        if (err := self.errors.get(name)) is not None:
            raise err

    @property
    def auth_kind(self) -> AuthKind:
        return self._auth_kind

    @property
    def supports_extras(self) -> bool:
        return self._auth_kind is not AuthKind.API_KEY

    @property
    def supports_transport_points(self) -> bool:
        return self._auth_kind is not AuthKind.API_KEY

    async def async_validate(self) -> TrekAccount:
        self._check("async_validate")
        return self.account

    async def async_get_trips(self, *, include_archived: bool = False) -> list[Trip]:
        self._check("async_get_trips")
        return [t for t in self.trips if include_archived or not t.archived]

    async def async_get_trip_detail(self, trip_id: int) -> TripDetail:
        self._check("async_get_trip_detail")
        return self.details.get(
            trip_id, TripDetail(trip=next(t for t in self.trips if t.id == trip_id))
        )

    async def async_get_stats(self) -> TravelStats:
        self._check("async_get_stats")
        return self.stats

    async def async_get_bucket_list(self) -> list[BucketItem]:
        self._check("async_get_bucket_list")
        return self.bucket_list

    async def async_get_unread_notifications(self) -> int:
        self._check("async_get_unread_notifications")
        if not self.supports_extras:
            raise TrekFeatureUnavailableError("notifications")
        return self.unread

    async def async_close(self) -> None:
        self.closed = True


def token_data(**overrides: Any) -> dict[str, Any]:
    """An OAuth token dict as stored by Home Assistant."""
    return {
        "access_token": "trekoa_" + "a" * 64,
        "refresh_token": "trekrf_" + "b" * 64,
        "token_type": "Bearer",
        "expires_in": 3600,
        "expires_at": 4102444800.0,
        "scope": " ".join(OAUTH_SCOPES),
        **overrides,
    }
