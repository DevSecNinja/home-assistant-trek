"""Tests for the MCP transport (``api/mcp.py``)."""

from __future__ import annotations

import asyncio
import json

import pytest
from aiohttp import ClientError, ClientSession

from custom_components.trek.api import (
    TrekAuthError,
    TrekConnectionError,
    TrekFeatureUnavailableError,
    TrekNotTrekError,
    TrekRateLimitError,
    TrekResponseError,
)
from custom_components.trek.api.mcp import (
    PROTOCOL_VERSION,
    TrekMcpSession,
    decode_messages,
)

from .conftest import (
    ACCESS_TOKEN,
    JSON_HEADERS,
    SSE_HEADERS,
    URL,
    FakeMcpServer,
    captured,
    sse,
    text_result,
    token_provider,
)


def make(session: ClientSession, url: str = URL) -> TrekMcpSession:
    return TrekMcpSession(session, url, token_provider, timeout=5)


def reply(result: object) -> object:
    """Queue helper: an SSE reply echoing the request id."""
    return lambda data: sse({"jsonrpc": "2.0", "id": data["id"], "result": result})


async def test_handshake_and_tool_call(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    mcp = make(session)

    assert await mcp.call_tool("get_unread_notification_count", {}) == {"count": 0}
    assert await mcp.call_tool("list_bucket_list") == json.loads(
        mcp_server.tools["list_bucket_list"]["content"][0]["text"]
    )

    init, notify, call, call2 = mcp_server.payloads
    assert init["method"] == "initialize"
    assert init["params"]["protocolVersion"] == PROTOCOL_VERSION
    assert init["params"]["clientInfo"]["name"] == "home-assistant-trek"
    assert notify == {"jsonrpc": "2.0", "method": "notifications/initialized"}
    assert "id" not in notify
    assert call["params"] == {"name": "get_unread_notification_count", "arguments": {}}
    assert call2["params"]["arguments"] == {}
    assert mcp_server.sessions_created == 1
    first, *rest = mcp_server.headers
    assert "Mcp-Session-Id" not in first
    for headers in mcp_server.headers:
        assert headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"
        assert headers["Accept"] == "application/json, text/event-stream"
        assert headers["MCP-Protocol-Version"] == PROTOCOL_VERSION
        assert headers["User-Agent"] == "HomeAssistant-TREK"
    assert {h["Mcp-Session-Id"] for h in rest} == {"session-1"}


async def test_url_already_pointing_at_mcp(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    mcp = make(session, f"{URL}/mcp/")
    assert await mcp.call_tool("get_unread_notification_count") == {"count": 0}


async def test_reinitialises_once_on_unknown_session(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    mcp = make(session)
    await mcp.call_tool("get_unread_notification_count")
    mcp_server.active.clear()

    assert await mcp.call_tool("get_unread_notification_count") == {"count": 0}

    assert mcp_server.sessions_created == 2
    assert mcp_server.headers[-1]["Mcp-Session-Id"] == "session-2"


async def test_gives_up_when_session_is_lost_again(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    mcp = make(session)
    await mcp.call_tool("get_unread_notification_count")
    mcp_server.active.clear()
    mcp_server.queue("tools/call", **captured("error_mcp_unknown_session"))
    mcp_server.queue("tools/call", **captured("error_mcp_unknown_session"))

    with pytest.raises(TrekResponseError, match="lost again"):
        await mcp.call_tool("get_unread_notification_count")
    assert mcp_server.sessions_created == 2


async def test_initialized_notification_rejected(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    mcp_server.queue(
        "notifications/initialized", **captured("error_mcp_unknown_session")
    )
    mcp = make(session)

    with pytest.raises(TrekResponseError, match="initialise"):
        await mcp.call_tool("get_unread_notification_count")

    # The next call starts over with a fresh handshake.
    assert await mcp.call_tool("get_unread_notification_count") == {"count": 0}
    assert mcp_server.sessions_created == 2


@pytest.mark.parametrize(
    ("init_result", "version"),
    [({"protocolVersion": "2025-11-25"}, "2025-11-25"), ({}, PROTOCOL_VERSION)],
)
async def test_server_without_session_ids(
    session: ClientSession,
    mcp_server: FakeMcpServer,
    init_result: dict[str, str],
    version: str,
) -> None:
    mcp_server.session_header = False
    mcp_server.queue(
        "initialize",
        text=lambda data: sse(
            {"jsonrpc": "2.0", "id": data["id"], "result": init_result}
        ),
        headers=SSE_HEADERS,
    )
    mcp = make(session)

    assert await mcp.call_tool("get_unread_notification_count") == {"count": 0}
    assert all("Mcp-Session-Id" not in h for h in mcp_server.headers)
    assert mcp_server.headers[-1]["MCP-Protocol-Version"] == version


async def test_calls_are_serialised(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    mcp = make(session)
    results = await asyncio.gather(
        *(mcp.call_tool("get_unread_notification_count") for _ in range(3))
    )
    assert results == [{"count": 0}] * 3
    assert mcp_server.sessions_created == 1


async def test_plain_json_response(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    mcp_server.queue(
        "tools/call",
        text=lambda data: json.dumps(
            {"jsonrpc": "2.0", "id": data["id"], "result": text_result({"a": 1})}
        ),
        headers=JSON_HEADERS,
    )
    assert await make(session).call_tool("anything") == {"a": 1}


async def test_sse_with_noise(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    def stream(data: dict[str, object]) -> str:
        body = json.dumps(
            {"jsonrpc": "2.0", "id": data["id"], "result": text_result([1, 2])}
        )
        head, tail = body.split(", ", 1)
        return (
            ": keep-alive\r\n\r\n"
            "event: ping\r\ndata: {}\r\n\r\n"
            "event: message\r\n"
            'data: {"jsonrpc":"2.0","method":"notifications/x"}\r\n\r\n'
            'data: {"jsonrpc":"2.0","id":999,"result":{}}\r\n\r\n'
            "id: 7\r\nevent: message\r\n"
            f"data: {head},\r\ndata: {tail}"
        )

    mcp_server.queue("tools/call", text=stream, headers=SSE_HEADERS)
    assert await make(session).call_tool("anything") == [1, 2]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (b"", []),
        (b"  \n", []),
        (b'[{"id": 1}, 5]', [{"id": 1}]),
        (b'"text"', []),
        (b"event: message\ndata: [1]\n\n", []),
        (b"event: message\ndata: \n\n", None),
        (b"event: other\ndata: nope\n\nevent:\ndata: {}\n", [{}]),
    ],
)
def test_decode_messages(body: bytes, expected: list[object] | None) -> None:
    if expected is None:
        with pytest.raises(TrekResponseError):
            decode_messages(body)
    else:
        assert decode_messages(body) == expected


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        (captured("error_mcp_no_token"), TrekAuthError),
        (captured("error_mcp_rest_api_key"), TrekAuthError),
        ({"status": 403, "text": "Forbidden"}, TrekFeatureUnavailableError),
        ({"status": 404, "text": "Cannot POST /mcp"}, TrekFeatureUnavailableError),
        ({"status": 429, "text": "slow down"}, TrekRateLimitError),
        ({"status": 502, "text": "Bad gateway"}, TrekConnectionError),
        (captured("error_mcp_no_session"), TrekResponseError),
        (
            {"status": 406, "headers": JSON_HEADERS, "text": '{"error": "x"}'},
            TrekResponseError,
        ),
        (captured("error_unknown_v1_path"), TrekNotTrekError),
        ({"exc": ClientError("boom")}, TrekConnectionError),
        ({"exc": TimeoutError()}, TrekConnectionError),
        ({"text": "event: message\ndata: {broken\n\n"}, TrekResponseError),
        ({"text": ""}, TrekResponseError),
    ],
)
async def test_initialize_errors(
    session: ClientSession,
    mcp_server: FakeMcpServer,
    kwargs: dict[str, object],
    error: type[Exception],
) -> None:
    mcp_server.queue("initialize", **kwargs)
    with pytest.raises(error):
        await make(session).call_tool("get_unread_notification_count")


async def test_error_messages(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    mcp_server.queue("initialize", **captured("error_mcp_no_session"))
    with pytest.raises(TrekResponseError, match="Server not initialized"):
        await make(session).call_tool("x")
    mcp_server.queue("initialize", **captured("error_mcp_no_token"))
    with pytest.raises(TrekAuthError, match="Access token required"):
        await make(session).call_tool("x")
    mcp_server.queue("initialize", status=401, text="nope")
    with pytest.raises(TrekAuthError, match="rejected"):
        await make(session).call_tool("x")


async def test_rate_limit_on_tool_call_keeps_session(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    mcp = make(session)
    mcp_server.queue(
        "tools/call",
        status=429,
        headers={**JSON_HEADERS, "Retry-After": "12"},
        text='{"error": "Too many requests"}',
    )
    with pytest.raises(TrekRateLimitError) as err:
        await mcp.call_tool("get_unread_notification_count")
    assert err.value.retry_after == 12
    assert await mcp.call_tool("get_unread_notification_count") == {"count": 0}
    assert mcp_server.sessions_created == 1


@pytest.mark.parametrize(
    ("result", "error", "match"),
    [
        (
            text_result("MCP error -32602: Tool create_trip not found", is_error=True),
            TrekFeatureUnavailableError,
            "create_trip",
        ),
        (
            text_result("Trip not found or access denied.", is_error=True),
            TrekResponseError,
            "Trip not found",
        ),
        ({"content": [], "isError": True}, TrekResponseError, "unknown error"),
        ({"content": [{"type": "image", "data": "x"}]}, TrekResponseError, "no text"),
        (text_result("not json"), TrekResponseError, "not valid JSON"),
        ({"content": "nope"}, TrekResponseError, "list"),
    ],
)
async def test_tool_errors(
    session: ClientSession,
    mcp_server: FakeMcpServer,
    result: object,
    error: type[Exception],
    match: str,
) -> None:
    mcp_server.queue("tools/call", text=reply(result), headers=SSE_HEADERS)
    with pytest.raises(error, match=match):
        await make(session).call_tool("some_tool")


async def test_unknown_tool_from_server(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    with pytest.raises(TrekFeatureUnavailableError):
        await make(session).call_tool("create_trip", {"title": "x"})


@pytest.mark.parametrize(
    ("message", "match"),
    [
        ({"error": {"code": -32602, "message": "Invalid params"}}, "Invalid params"),
        ({"error": "plain"}, "plain"),
        ({"result": "not an object"}, "object"),
    ],
)
async def test_jsonrpc_errors(
    session: ClientSession,
    mcp_server: FakeMcpServer,
    message: dict[str, object],
    match: str,
) -> None:
    mcp_server.queue(
        "tools/call",
        text=lambda data: sse({"jsonrpc": "2.0", "id": data["id"], **message}),
        headers=SSE_HEADERS,
    )
    with pytest.raises(TrekResponseError, match=match):
        await make(session).call_tool("x")


async def test_close_deletes_session(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    mcp = make(session)
    await mcp.close()
    assert mcp_server.deleted == []

    await mcp.call_tool("get_unread_notification_count")
    await mcp.close()
    assert mcp_server.deleted == ["session-1"]
    assert mcp_server.headers[-1]["Authorization"] == f"Bearer {ACCESS_TOKEN}"

    await mcp.call_tool("get_unread_notification_count")
    assert mcp_server.sessions_created == 2


async def test_close_keeps_negotiated_version(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    mcp_server.active.add("session-x")
    mcp_server.queue(
        "initialize",
        text=lambda data: sse(
            {
                "jsonrpc": "2.0",
                "id": data["id"],
                "result": {"protocolVersion": "2025-11-25"},
            }
        ),
        headers={**SSE_HEADERS, "Mcp-Session-Id": "session-x"},
    )
    mcp = make(session)
    await mcp.call_tool("get_unread_notification_count")
    await mcp.close()

    assert mcp_server.deleted == ["session-x"]
    assert mcp_server.headers[-1]["MCP-Protocol-Version"] == "2025-11-25"


@pytest.mark.parametrize(
    "kwargs",
    [{"status": 500}, {"exc": ClientError()}, {"status": 404, "text": "gone"}],
)
async def test_close_ignores_errors(
    session: ClientSession, mcp_server: FakeMcpServer, kwargs: dict[str, object]
) -> None:
    mcp = make(session)
    await mcp.call_tool("get_unread_notification_count")
    mcp_server.queue("delete", **kwargs)
    await mcp.close()
    assert mcp_server.deleted == ["session-1"]


async def test_close_ignores_token_errors(
    session: ClientSession, mcp_server: FakeMcpServer
) -> None:
    calls = 0

    async def flaky() -> str:
        nonlocal calls
        calls += 1
        if calls > 3:
            raise TrekAuthError("expired")
        return ACCESS_TOKEN

    mcp = TrekMcpSession(session, URL, flaky)
    await mcp.call_tool("get_unread_notification_count")
    await mcp.close()
    assert mcp_server.deleted == []
