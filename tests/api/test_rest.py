"""Tests for the REST (API key) client (``api/rest.py``)."""

from __future__ import annotations

import hashlib
from datetime import date, datetime, time
from typing import Any

import pytest
from aiohttp import ClientError, ClientSession
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.trek.api import (
    Accommodation,
    AuthKind,
    BucketItem,
    Day,
    Place,
    Reservation,
    StatsTrip,
    TravelStats,
    TrekAuthError,
    TrekConnectionError,
    TrekFeatureUnavailableError,
    TrekNotTrekError,
    TrekPermissionError,
    TrekRateLimitError,
    TrekResponseError,
    TrekUnsupportedVersionError,
    Trip,
)
from custom_components.trek.api.rest import API_KEY_SCOPES, TrekRestClient

from .conftest import JSON_HEADERS, URL, captured, load, ok

API_KEY = "trek_" + "0123456789abcdef" * 3
V1 = f"{URL}/api/v1"
PROBE = f"{V1}/trips"


@pytest.fixture
def client(session: ClientSession) -> TrekRestClient:
    return TrekRestClient(session, f"{URL}/", API_KEY, timeout=5)


def mock_healthy(aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{URL}/api/health", **ok({"status": "ok"}))
    aioclient_mock.get(f"{URL}/api/auth/app-config", **ok(load("app_config")))


async def test_properties(client: TrekRestClient) -> None:
    assert client.auth_kind is AuthKind.API_KEY
    assert client.supports_extras is False
    assert client.supports_transport_points is False
    with pytest.raises(TrekFeatureUnavailableError):
        await client.async_get_unread_notifications()
    await client.async_close()


async def test_validate(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_healthy(aioclient_mock)
    aioclient_mock.get(f"{V1}/trips", **ok(load("api_v1_trips")))
    aioclient_mock.get(f"{V1}/stats", **ok(load("api_v1_stats")))
    aioclient_mock.get(f"{PROBE}/7?include=reservations,accommodations", **ok({}))
    aioclient_mock.get(f"{V1}/bucket-list", **ok(load("api_v1_bucket_list")))

    account = await client.async_validate()

    digest = hashlib.sha256(API_KEY.encode()).hexdigest()[:16]
    assert account.unique_id == f"api_key:{digest}"
    assert account.username is None
    assert client.server_version == "5.3.1"
    assert client.granted_scopes == frozenset(API_KEY_SCOPES)
    assert [str(c[1]) for c in aioclient_mock.mock_calls] == [
        f"{URL}/api/health",
        f"{URL}/api/auth/app-config",
        f"{V1}/trips",
        f"{V1}/stats",
        f"{PROBE}/7?include=reservations,accommodations",
        f"{V1}/bucket-list",
    ]
    for _, _, _, headers in aioclient_mock.mock_calls[2:]:
        assert headers["Authorization"] == f"Bearer {API_KEY}"
        assert headers["Accept"] == "application/json"
        assert headers["User-Agent"] == "HomeAssistant-TREK"
    for _, _, _, headers in aioclient_mock.mock_calls[:2]:
        assert "Authorization" not in headers


def _scope_forbidden(scope: str) -> dict[str, Any]:
    return ok(
        {
            "error": f"This API key is not allowed to read {scope}",
            "code": "API_SCOPE_FORBIDDEN",
            "required_scope": scope,
        },
        status=403,
    )


async def test_validate_probes_refused_scopes(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    """Each refused section is dropped; the trip ID falls back to a sentinel."""
    mock_healthy(aioclient_mock)
    aioclient_mock.get(f"{V1}/trips", **ok({"trips": [{"title": "no id"}]}))
    aioclient_mock.get(f"{V1}/stats", **ok(load("api_v1_stats")))
    sentinel = f"{PROBE}/9007199254740991"
    aioclient_mock.get(
        f"{sentinel}?include=reservations,accommodations",
        **_scope_forbidden("reservations"),
    )
    aioclient_mock.get(
        f"{sentinel}?include=accommodations", **captured("error_trip_not_found")
    )
    aioclient_mock.get(
        f"{V1}/bucket-list", **captured("error_missing_scope_bucket_list")
    )

    await client.async_validate()

    assert client.granted_scopes == frozenset(API_KEY_SCOPES) - {
        "reservations",
        "bucket-list",
    }


async def test_validate_probe_refuses_every_section(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_healthy(aioclient_mock)
    aioclient_mock.get(f"{V1}/trips", **ok(load("api_v1_trips")))
    aioclient_mock.get(f"{V1}/stats", **ok(load("api_v1_stats")))
    aioclient_mock.get(
        f"{PROBE}/7?include=reservations,accommodations",
        **_scope_forbidden("accommodations"),
    )
    aioclient_mock.get(
        f"{PROBE}/7?include=reservations", **_scope_forbidden("reservations")
    )
    aioclient_mock.get(f"{V1}/bucket-list", **ok(load("api_v1_bucket_list")))

    await client.async_validate()

    assert not {"reservations", "accommodations"} & client.granted_scopes


async def test_validate_probe_reraises_other_scopes(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    """A 403 that names no probed section is a real permission problem."""
    mock_healthy(aioclient_mock)
    aioclient_mock.get(f"{V1}/trips", **ok(load("api_v1_trips")))
    aioclient_mock.get(f"{V1}/stats", **ok(load("api_v1_stats")))
    aioclient_mock.get(
        f"{PROBE}/7?include=reservations,accommodations", **_scope_forbidden("days")
    )
    with pytest.raises(TrekPermissionError):
        await client.async_validate()


async def test_validate_unsupported_version(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{URL}/api/health", **ok({"status": "ok"}))
    aioclient_mock.get(f"{URL}/api/auth/app-config", **ok({"version": "5.2.9"}))
    with pytest.raises(TrekUnsupportedVersionError, match=r"5\.2\.9"):
        await client.async_validate()
    assert client.server_version is None
    assert len(aioclient_mock.mock_calls) == 2


@pytest.mark.parametrize(
    ("health", "error"),
    [
        (captured("error_unknown_v1_path"), TrekNotTrekError),
        ({"status": 404, "headers": JSON_HEADERS, "text": "{}"}, TrekNotTrekError),
        ({"status": 200, "headers": JSON_HEADERS, "text": "<html>"}, TrekNotTrekError),
        ({"status": 503, "text": "down"}, TrekConnectionError),
        ({"exc": ClientError()}, TrekConnectionError),
        ({"exc": TimeoutError()}, TrekConnectionError),
    ],
)
async def test_validate_health_errors(
    client: TrekRestClient,
    aioclient_mock: AiohttpClientMocker,
    health: dict[str, Any],
    error: type[Exception],
) -> None:
    aioclient_mock.get(f"{URL}/api/health", **health)
    with pytest.raises(error):
        await client.async_validate()


@pytest.mark.parametrize(
    ("trips", "error"),
    [
        ("error_bad_api_key", TrekAuthError),
        ("error_no_token", TrekAuthError),
        ("error_missing_scope", TrekPermissionError),
        ("error_unknown_v1_path", TrekNotTrekError),
        ("error_rate_limited", TrekRateLimitError),
    ],
)
async def test_validate_trips_errors(
    client: TrekRestClient,
    aioclient_mock: AiohttpClientMocker,
    trips: str,
    error: type[Exception],
) -> None:
    mock_healthy(aioclient_mock)
    aioclient_mock.get(f"{V1}/trips", **captured(trips))
    with pytest.raises(error):
        await client.async_validate()


async def test_validate_needs_stats_scope(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_healthy(aioclient_mock)
    aioclient_mock.get(f"{V1}/trips", **ok(load("api_v1_trips")))
    aioclient_mock.get(
        f"{V1}/stats",
        **ok(
            {"error": "no", "code": "API_SCOPE_FORBIDDEN", "required_scope": "stats"},
            403,
        ),
    )
    with pytest.raises(TrekPermissionError) as err:
        await client.async_validate()
    assert err.value.missing_scopes == ("stats",)


async def test_get_trips(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    payload = load("api_v1_trips")
    payload["trips"].append(
        {"id": 9, "title": "Old", "archived": True, "start_date": None}
    )
    aioclient_mock.get(f"{V1}/trips", **ok(payload))

    trips = await client.async_get_trips()
    assert [t.id for t in trips] == [7, 6, 8]
    assert trips[1] == Trip(
        id=6,
        title="E2E Lisbon city break",
        description="Seeded trip that is in progress today.",
        start_date=date(2026, 12, 26),
        end_date=date(2026, 12, 31),
        currency="EUR",
        archived=False,
    )
    archived = (await client.async_get_trips(include_archived=True))[-1]
    assert archived == Trip(9, "Old", None, None, None, None, True)


async def test_get_trip_detail(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{V1}/trips/6", **ok(load("api_v1_trip_detail")))

    detail = await client.async_get_trip_detail(6)

    assert detail.trip.id == 6
    assert len(detail.days) == 6
    assert detail.days[0] == Day(
        date=date(2026, 12, 26),
        day_number=1,
        title="Arrival and Belem",
        places=(
            Place(
                name="Belem Tower",
                address="Av. Brasilia, 1400-038 Lisboa",
                latitude=38.6916,
                longitude=-9.216,
                start_time=time(10, 0),
                end_time=time(11, 30),
            ),
            Place(
                name="Time Out Market",
                address="Av. 24 de Julho 49, Lisboa",
                latitude=38.7069,
                longitude=-9.1459,
                start_time=time(13, 0),
                end_time=time(14, 0),
            ),
        ),
    )
    assert detail.days[1].title is None
    assert detail.days[2].places[1].end_time is None
    assert detail.reservations == (
        Reservation(
            title="Hotel Avenida Palace",
            type="hotel",
            status="confirmed",
            location=None,
            start=date(2026, 12, 26),
            end=None,
        ),
        Reservation(
            title="KL1691 AMS to LIS",
            type="flight",
            status="confirmed",
            location="AMS -> LIS",
            start=datetime(2026, 12, 26, 7, 5),
            end=datetime(2026, 12, 26, 9, 0),
        ),
        Reservation(
            title="Dinner at Cervejaria Ramiro",
            type="restaurant",
            status="confirmed",
            location="Av. Almirante Reis 1, Lisboa",
            start=datetime(2026, 12, 28, 20, 0),
            end=None,
        ),
        Reservation(
            title="KL1694 LIS to AMS",
            type="flight",
            status="confirmed",
            location="LIS -> AMS",
            start=datetime(2026, 12, 31, 18, 40),
            end=datetime(2026, 12, 31, 22, 30),
        ),
        Reservation(
            title="Fado show tickets",
            type="event",
            status="pending",
            location="Alfama",
            start=None,
            end=None,
        ),
    )
    assert detail.accommodations == (
        Accommodation(
            name="Hotel Avenida Palace",
            address="R. 1 de Dezembro 123, Lisboa",
            start_date=date(2026, 12, 26),
            end_date=date(2026, 12, 31),
            check_in=time(15, 0),
            check_out=time(11, 0),
            latitude=38.714,
            longitude=-9.1413,
        ),
    )
    assert detail.unplanned_places == (
        Place(
            name="Pasteis de Belem",
            address="R. de Belem 84-92, Lisboa",
            latitude=38.6975,
            longitude=-9.2032,
        ),
    )
    assert detail.budget is None
    assert detail.packing is None
    assert detail.todos is None


@pytest.mark.parametrize(
    ("fixture", "trip_id"),
    [("api_v1_trip_detail_past", 8), ("api_v1_trip_detail_upcoming", 7)],
)
async def test_get_other_trip_details(
    client: TrekRestClient,
    aioclient_mock: AiohttpClientMocker,
    fixture: str,
    trip_id: int,
) -> None:
    payload = load(fixture)
    aioclient_mock.get(f"{V1}/trips/{trip_id}", **ok(payload))
    detail = await client.async_get_trip_detail(trip_id)
    assert detail.trip.id == trip_id
    assert len(detail.days) == len(payload["days"])
    assert len(detail.accommodations) == len(payload["accommodations"])


async def test_get_trip_detail_minimal(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        f"{V1}/trips/3",
        **ok(
            {
                "id": 3,
                "title": "Bare",
                "unknown": {"ignored": True},
                "days": [
                    {
                        "day_number": "2",
                        "places": [{"name": "X", "category": "Food", "time": "25:99"}],
                        "reservations": [
                            {"title": "R", "time": "2026-13-01", "end_time": 5}
                        ],
                    }
                ],
            }
        ),
    )
    detail = await client.async_get_trip_detail(3)
    assert detail.days == (
        Day(
            date=None,
            day_number=2,
            title=None,
            places=(Place(name="X", category="Food"),),
        ),
    )
    assert detail.reservations == (
        Reservation(
            title="R", type="other", status=None, location=None, start=None, end=None
        ),
    )
    assert detail.accommodations == ()
    assert detail.unplanned_places == ()


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"title": "no id"},
        {"id": 1, "title": "x", "days": {}},
        {"id": 1, "title": "x", "days": [{"title": "no number"}]},
        {"id": 1, "title": "x", "accommodations": [{"address": "no name"}]},
        {"id": 1, "title": "x", "unplanned_places": [{"address": "no name"}]},
    ],
)
async def test_get_trip_detail_malformed(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker, payload: Any
) -> None:
    aioclient_mock.get(f"{V1}/trips/1", **ok(payload))
    with pytest.raises(TrekResponseError):
        await client.async_get_trip_detail(1)


@pytest.mark.parametrize(
    ("fixture", "error"),
    [
        ("error_trip_not_found", TrekResponseError),
        ("error_invalid_trip_id", TrekResponseError),
        ("error_unknown_v1_path", TrekNotTrekError),
    ],
)
async def test_get_trip_detail_errors(
    client: TrekRestClient,
    aioclient_mock: AiohttpClientMocker,
    fixture: str,
    error: type[Exception],
) -> None:
    aioclient_mock.get(f"{V1}/trips/99", **captured(fixture))
    with pytest.raises(error):
        await client.async_get_trip_detail(99)


async def test_not_found_html(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{V1}/trips/99", status=404, text="<h1>Not found</h1>")
    with pytest.raises(TrekNotTrekError):
        await client.async_get_trip_detail(99)


async def test_forbidden_without_scope(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{V1}/trips", **ok({"error": "Forbidden"}, 403))
    with pytest.raises(TrekPermissionError, match="Forbidden") as err:
        await client.async_get_trips()
    assert err.value.missing_scopes == ()


async def test_get_stats(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{V1}/stats", **ok(load("api_v1_stats")))
    assert await client.async_get_stats() == TravelStats(
        total_trips=2,
        countries=2,
        cities=4,
        places=15,
        days=7,
        distance_km=0.0,
        last_trip=StatsTrip(
            title="E2E Lisbon city break",
            start_date=date(2026, 12, 26),
            end_date=date(2026, 12, 31),
            countries=("PT",),
        ),
    )


@pytest.mark.parametrize(
    ("last_trip", "expected"),
    [
        (None, None),
        ({"start_date": "2026-10-14", "countries": ["IT"]}, None),
        ({"title": "Rome", "country": "IT"}, None),
        (
            {"title": "Rome", "start_date": None, "countries": []},
            StatsTrip(title="Rome", start_date=None, end_date=None, countries=()),
        ),
        (
            {
                "title": "Rome",
                "start_date": "2026-10-14",
                "end_date": "2026-10-17",
                "countries": ["it", "VA", "", 3, "IT"],
            },
            StatsTrip(
                title="Rome",
                start_date=date(2026, 10, 14),
                end_date=date(2026, 10, 17),
                countries=("IT", "VA"),
            ),
        ),
    ],
)
async def test_get_stats_last_trip(
    client: TrekRestClient,
    aioclient_mock: AiohttpClientMocker,
    last_trip: Any,
    expected: StatsTrip | None,
) -> None:
    """``last_trip`` needs a title and a ``countries`` list (older TREK)."""
    aioclient_mock.get(
        f"{V1}/stats", **ok({**load("api_v1_stats"), "last_trip": last_trip})
    )
    assert (await client.async_get_stats()).last_trip == expected


async def test_get_bucket_list(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{V1}/bucket-list", **ok(load("api_v1_bucket_list")))
    assert await client.async_get_bucket_list() == [
        BucketItem(name="Patagonia W trek", country_code="CL", target="2028-01"),
        BucketItem(name="Hokkaido powder", country_code="JP", target=None),
        BucketItem(
            name="Northern lights in Tromso", country_code="NO", target="2027-02"
        ),
    ]


async def test_get_bucket_list_forbidden(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        f"{V1}/bucket-list", **captured("error_missing_scope_bucket_list")
    )
    with pytest.raises(TrekPermissionError) as err:
        await client.async_get_bucket_list()
    assert err.value.missing_scopes == ("bucket-list",)


async def test_rate_limited(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{V1}/stats", **captured("error_rate_limited"))
    with pytest.raises(TrekRateLimitError, match="slow down") as err:
        await client.async_get_stats()
    assert err.value.retry_after is None


async def test_rate_limited_with_retry_after(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        f"{V1}/stats", status=429, headers={"Retry-After": "30"}, text="Too many"
    )
    with pytest.raises(TrekRateLimitError) as err:
        await client.async_get_stats()
    assert err.value.retry_after == 30.0


@pytest.mark.parametrize(
    "kwargs",
    [{"status": 500, "text": "oops"}, {"exc": ClientError()}, {"exc": TimeoutError()}],
)
async def test_connection_errors(
    client: TrekRestClient, aioclient_mock: AiohttpClientMocker, kwargs: dict[str, Any]
) -> None:
    aioclient_mock.get(f"{V1}/stats", **kwargs)
    with pytest.raises(TrekConnectionError):
        await client.async_get_stats()
