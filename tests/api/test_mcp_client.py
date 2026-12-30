"""Tests for the OAuth/MCP client (``api/mcp_client.py``)."""

from __future__ import annotations

import json
from datetime import date, datetime, time
from typing import Any
from unittest.mock import patch

import pytest
from aiohttp import ClientSession
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.trek.api import (
    Accommodation,
    AuthKind,
    BucketItem,
    Budget,
    ChecklistItem,
    Place,
    Reservation,
    ReservationEndpoint,
    TravelStats,
    TrekAccount,
    TrekAuthError,
    TrekFeatureUnavailableError,
    TrekResponseError,
    TrekUnsupportedVersionError,
    Trip,
)
from custom_components.trek.api._parse import async_request
from custom_components.trek.api.mcp_client import TrekMcpClient

from .conftest import (
    ACCESS_TOKEN,
    URL,
    FakeMcpServer,
    captured,
    load,
    ok,
    text_result,
    token_provider,
)


@pytest.fixture
def client(session: ClientSession) -> TrekMcpClient:
    return TrekMcpClient(session, f"{URL}/", token_provider, AuthKind.OAUTH)


@pytest.fixture(autouse=True)
def app_config(aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{URL}/api/auth/app-config", **ok(load("app_config")))


def summary() -> dict[str, Any]:
    """The decoded ``get_trip_summary`` fixture."""
    payload: dict[str, Any] = json.loads(
        load("mcp_get_trip_summary")["result"]["content"][0]["text"]
    )
    return payload


async def test_properties(session: ClientSession) -> None:
    client = TrekMcpClient(
        session, URL, token_provider, AuthKind.CLIENT_CREDENTIALS, timeout=3
    )
    assert client.auth_kind is AuthKind.CLIENT_CREDENTIALS
    assert client.supports_extras is True
    assert client.supports_transport_points is True
    assert client.server_version is None
    assert client.granted_scopes is None
    scoped = TrekMcpClient(
        session,
        URL,
        token_provider,
        AuthKind.OAUTH,
        scopes_provider=lambda: frozenset({"trips:read"}),
    )
    assert scoped.granted_scopes == frozenset({"trips:read"})


async def test_validate(
    client: TrekMcpClient,
    aioclient_mock: AiohttpClientMocker,
    mcp_server: FakeMcpServer,
) -> None:
    aioclient_mock.get(f"{URL}/oauth/userinfo", **ok(load("oauth_userinfo")))

    assert await client.async_validate() == TrekAccount(
        unique_id="2", username="SsoUser", email="sso.user@hatrek.test"
    )
    assert client.server_version == "5.3.1"
    assert "Authorization" not in aioclient_mock.mock_calls[0][3]
    userinfo_headers = aioclient_mock.mock_calls[1][3]
    assert userinfo_headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"
    assert [c["params"]["name"] for c in mcp_server.calls("tools/call")] == [
        "list_trips"
    ]


async def test_validate_forwards_timeout(
    session: ClientSession,
    aioclient_mock: AiohttpClientMocker,
    mcp_server: FakeMcpServer,
) -> None:
    aioclient_mock.get(f"{URL}/oauth/userinfo", **ok(load("oauth_userinfo")))
    client = TrekMcpClient(session, URL, token_provider, AuthKind.OAUTH, timeout=3)

    with patch(
        "custom_components.trek.api.oauth.async_request", wraps=async_request
    ) as request:
        await client.async_validate()

    request.assert_called_once()
    assert request.call_args.kwargs["request_timeout"] == 3


async def test_validate_unsupported_version(
    client: TrekMcpClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/auth/app-config", **ok({"version": "4.9.0-rc.1"}))
    with pytest.raises(TrekUnsupportedVersionError):
        await client.async_validate()
    assert len(aioclient_mock.mock_calls) == 1


async def test_validate_rejected_token(
    client: TrekMcpClient, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{URL}/oauth/userinfo", **captured("error_mcp_no_token"))
    with pytest.raises(TrekAuthError):
        await client.async_validate()


async def test_validate_mcp_disabled(
    client: TrekMcpClient,
    aioclient_mock: AiohttpClientMocker,
    mcp_server: FakeMcpServer,
) -> None:
    aioclient_mock.get(f"{URL}/oauth/userinfo", **ok(load("oauth_userinfo")))
    mcp_server.queue("initialize", **ok({"error": "MCP is disabled"}, 403))
    with pytest.raises(TrekFeatureUnavailableError):
        await client.async_validate()


async def test_get_trips(client: TrekMcpClient, mcp_server: FakeMcpServer) -> None:
    trips = await client.async_get_trips()
    assert [t.id for t in trips] == [7, 8, 6]
    assert trips[0] == Trip(
        id=7,
        title="E2E Japan spring trip",
        description="Seeded trip that starts in a few weeks.",
        start_date=date(2027, 2, 6),
        end_date=date(2027, 2, 15),
        currency="JPY",
        archived=False,
    )
    assert mcp_server.calls("tools/call")[0]["params"]["arguments"] == {
        "include_archived": False
    }


async def test_get_trips_archived(
    client: TrekMcpClient, mcp_server: FakeMcpServer
) -> None:
    mcp_server.tools["list_trips"] = text_result(
        {"trips": [{"id": 1, "title": "A", "is_archived": 1}, {"id": 2, "title": "B"}]}
    )
    assert [t.id for t in await client.async_get_trips()] == [2]
    trips = await client.async_get_trips(include_archived=True)
    assert [(t.id, t.archived) for t in trips] == [(1, True), (2, False)]
    assert mcp_server.calls("tools/call")[-1]["params"]["arguments"] == {
        "include_archived": True
    }


async def test_get_trip_detail(
    client: TrekMcpClient, mcp_server: FakeMcpServer
) -> None:
    detail = await client.async_get_trip_detail(6)

    assert mcp_server.calls("tools/call")[0]["params"] == {
        "name": "get_trip_summary",
        "arguments": {"tripId": 6},
    }
    assert detail.trip.id == 6
    assert detail.trip.archived is False
    assert [d.date for d in detail.days] == [date(2026, 12, d) for d in range(26, 32)]
    # The stay's own assignment is reported as an accommodation, as on /api/v1.
    assert [p.name for p in detail.days[0].places] == ["Belem Tower", "Time Out Market"]
    assert detail.days[0].places[0] == Place(
        name="Belem Tower",
        address="Av. Brasilia, 1400-038 Lisboa",
        latitude=38.6916,
        longitude=-9.216,
        start_time=time(10, 0),
        end_time=time(11, 30),
    )
    assert detail.days[1].title is None
    assert detail.reservations[:3] == (
        Reservation(
            title="Fado show tickets",
            type="event",
            status="pending",
            location="Alfama",
            start=None,
            end=None,
            id=26,
            trip_id=6,
        ),
        Reservation(
            title="Hotel Avenida Palace",
            type="hotel",
            status="confirmed",
            location=None,
            start=date(2026, 12, 26),
            end=None,
            id=22,
            trip_id=6,
        ),
        Reservation(
            title="KL1691 AMS to LIS",
            type="flight",
            status="confirmed",
            location="AMS -> LIS",
            start=datetime(2026, 12, 26, 7, 5),
            end=datetime(2026, 12, 26, 9, 0),
            id=23,
            trip_id=6,
        ),
    )
    assert len(detail.reservations) == 5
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
    # get_trip_summary has no unplanned places.
    assert detail.unplanned_places == ()
    assert detail.budget == Budget(
        currency="EUR",
        total=1205.73,
        by_category={
            "transport": 286.4,
            "accommodation": 742.0,
            "activities": 88.83,
            "food": 88.5,
        },
        item_count=4,
        unconverted_count=0,
    )
    assert detail.packing is not None
    assert [(p.name, p.checked) for p in detail.packing] == [
        ("Passport", True),
        ("Phone charger", True),
        ("Sunscreen", False),
        ("Walking shoes", True),
        ("Rain jacket", False),
    ]
    assert detail.packing[0] == ChecklistItem(
        id=16, name="Passport", checked=True, category="documents"
    )
    assert detail.todos == (
        ChecklistItem(
            id=8,
            name="Check in online for return flight",
            checked=False,
            due_date=date(2026, 12, 29),
            description="Opens 30h before departure",
        ),
        ChecklistItem(
            id=9,
            name="Buy Viva Viagem card",
            checked=False,
            due_date=date(2026, 12, 26),
        ),
        ChecklistItem(
            id=10,
            name="Book Sintra train",
            checked=False,
            due_date=date(2026, 12, 27),
            description="Rossio station",
        ),
    )


async def test_get_trip_detail_variants(
    client: TrekMcpClient, mcp_server: FakeMcpServer
) -> None:
    data = summary()
    for key in ("budget", "packing"):
        del data[key]
    data["todos"] = {"items": [{"id": 1, "name": "T", "checked": True}]}
    day = data["days"][0]
    day["assignments"][0]["assignment_time"] = "08:15"
    day["assignments"][0]["place"]["category"] = {"id": 3, "name": "Sights"}
    day["assignments"][1]["place"]["category"] = "Food"
    day["assignments"].append({"id": 99, "place": None})
    data["reservations"][1]["place_name"] = "Hotel place"
    data["reservations"][0]["endpoints"] = None
    data["reservations"][2]["endpoints"] = [
        {
            "role": "to",
            "sequence": 2,
            "name": "Lisbon",
            "code": "LIS",
            "lat": 38.77,
            "lng": "-9.13",
        },
        {
            "role": "from",
            "sequence": 0,
            "name": "Amsterdam Schiphol",
            "code": "AMS",
            "lat": 52.31,
            "lng": 4.76,
        },
        {"name": "Porto", "lat": 41.24, "lng": -8.68},
        {"role": "stop", "sequence": 3, "name": "Nowhere", "lat": None, "lng": 1.0},
        {"role": "stop", "sequence": 4, "name": "", "lat": 1.0, "lng": 1.0},
        "not an endpoint",
    ]
    accommodation = data["accommodations"][0]
    accommodation["place_name"] = None
    accommodation["end_day_id"] = None
    accommodation["start_day_id"] = 12345
    accommodation["place_lat"] = None
    mcp_server.tools["get_trip_summary"] = text_result(data)

    detail = await client.async_get_trip_detail(6)

    first, second = detail.days[0].places
    assert first.start_time == time(8, 15)
    assert first.end_time == time(11, 30)
    assert first.category == "Sights"
    assert second.category == "Food"
    assert detail.reservations[1].location == "Hotel place"
    assert detail.reservations[0].endpoints == ()
    assert detail.reservations[2].endpoints == (
        ReservationEndpoint(
            role="from",
            sequence=0,
            name="Amsterdam Schiphol",
            latitude=52.31,
            longitude=4.76,
            code="AMS",
        ),
        ReservationEndpoint(
            role="stop", sequence=0, name="Porto", latitude=41.24, longitude=-8.68
        ),
        ReservationEndpoint(
            role="to",
            sequence=2,
            name="Lisbon",
            latitude=38.77,
            longitude=-9.13,
            code="LIS",
        ),
    )
    assert detail.accommodations[0].name == "Hotel Avenida Palace"
    assert detail.accommodations[0].start_date is None
    assert detail.accommodations[0].end_date is None
    assert detail.accommodations[0].latitude is None
    assert detail.accommodations[0].longitude == -9.1413
    assert detail.budget is None
    assert detail.packing is None
    assert detail.todos == (ChecklistItem(id=1, name="T", checked=True),)


async def test_get_trip_detail_empty_extras(
    client: TrekMcpClient, mcp_server: FakeMcpServer
) -> None:
    mcp_server.tools["get_trip_summary"] = text_result(
        {
            "trip": {"id": 7, "title": "Empty"},
            "days": [{"day_number": 1}],
            "budget": {"items": [{}, {}], "by_category": None},
            "packing": [],
            "todos": [],
        }
    )
    detail = await client.async_get_trip_detail(7)
    assert detail.days[0].date is None
    assert detail.budget == Budget(currency=None, total=0.0, item_count=2)
    assert detail.packing == ()
    assert detail.todos == ()


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("trip"),
        lambda d: d["accommodations"][0].update(
            place_name=None, reservation_title=None
        ),
        lambda d: d["todos"].append({"name": "no id"}),
        lambda d: d["days"][0]["assignments"][0]["place"].pop("name"),
    ],
)
async def test_get_trip_detail_malformed(
    client: TrekMcpClient, mcp_server: FakeMcpServer, mutate: Any
) -> None:
    data = summary()
    mutate(data)
    mcp_server.tools["get_trip_summary"] = text_result(data)
    with pytest.raises(TrekResponseError):
        await client.async_get_trip_detail(6)


async def test_get_trip_detail_not_found(
    client: TrekMcpClient, mcp_server: FakeMcpServer
) -> None:
    mcp_server.tools["get_trip_summary"] = text_result(
        "Trip not found or access denied.", is_error=True
    )
    with pytest.raises(TrekResponseError):
        await client.async_get_trip_detail(999)


async def test_get_stats(client: TrekMcpClient, mcp_server: FakeMcpServer) -> None:
    assert await client.async_get_stats() == TravelStats(
        total_trips=2, countries=2, cities=4, places=15, days=7, distance_km=0.0
    )
    assert mcp_server.calls("tools/call")[0]["params"]["arguments"] == {}


async def test_get_stats_without_travel_section(
    client: TrekMcpClient, mcp_server: FakeMcpServer
) -> None:
    data = json.loads(mcp_server.tools["get_atlas_stats"]["content"][0]["text"])
    del data["travel"]
    mcp_server.tools["get_atlas_stats"] = text_result(data)
    assert await client.async_get_stats() == TravelStats(
        total_trips=2, countries=2, cities=4, places=15, days=7, distance_km=0.0
    )

    mcp_server.tools["get_atlas_stats"] = text_result({"unexpected": True})
    with pytest.raises(TrekResponseError):
        await client.async_get_stats()


async def test_get_bucket_list(
    client: TrekMcpClient, mcp_server: FakeMcpServer
) -> None:
    assert await client.async_get_bucket_list() == [
        BucketItem(
            name="Northern lights in Tromso", country_code="NO", target="2027-02"
        ),
        BucketItem(name="Hokkaido powder", country_code="JP", target=None),
        BucketItem(name="Patagonia W trek", country_code="CL", target="2028-01"),
    ]


async def test_get_unread_notifications(
    client: TrekMcpClient, mcp_server: FakeMcpServer
) -> None:
    assert await client.async_get_unread_notifications() == 0
    mcp_server.tools["get_unread_notification_count"] = text_result({"count": 4})
    assert await client.async_get_unread_notifications() == 4


async def test_tool_out_of_scope(
    client: TrekMcpClient, mcp_server: FakeMcpServer
) -> None:
    del mcp_server.tools["get_unread_notification_count"]
    with pytest.raises(TrekFeatureUnavailableError):
        await client.async_get_unread_notifications()


async def test_close(client: TrekMcpClient, mcp_server: FakeMcpServer) -> None:
    await client.async_get_bucket_list()
    await client.async_close()
    assert mcp_server.deleted == ["session-1"]
