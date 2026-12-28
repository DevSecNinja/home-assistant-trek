"""Fixtures for the API client tests: real TREK payloads and a fake MCP server."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import pytest
from aiohttp import ClientSession
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)
from yarl import URL as YURL

FIXTURES = Path(__file__).parent.parent / "fixtures" / "trek"
URL = "https://trek.example.com"
MCP_URL = f"{URL}/mcp"
JSON_HEADERS = {"Content-Type": "application/json; charset=utf-8"}
SSE_HEADERS = {"Content-Type": "text/event-stream"}
ACCESS_TOKEN = "trekoa_" + "a" * 64


def load(name: str) -> Any:
    """Load ``tests/fixtures/trek/<name>.json``."""
    return json.loads((FIXTURES / f"{name}.json").read_text())


def ok(body: Any, status: int = 200) -> dict[str, Any]:
    """Mock kwargs for a JSON response."""
    return {"status": status, "text": json.dumps(body), "headers": JSON_HEADERS}


def captured(name: str) -> dict[str, Any]:
    """Mock kwargs replaying an ``error_*`` fixture exactly as captured."""
    fixture = load(name)
    body = fixture["body"]
    text = body["_non_json_body"] if "_non_json_body" in body else json.dumps(body)
    return {"status": fixture["status"], "headers": fixture["headers"], "text": text}


def sse(*messages: Any, prefix: str = "") -> str:
    """Encode JSON-RPC messages as TREK does: one ``message`` event each."""
    return prefix + "".join(
        f"event: message\ndata: {json.dumps(m)}\n\n" for m in messages
    )


def tool_result(name: str) -> dict[str, Any]:
    """The captured ``result`` of an ``mcp_<name>`` fixture."""
    result: dict[str, Any] = load(f"mcp_{name}")["result"]
    return result


def text_result(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    """A tool result whose text content is ``payload`` (JSON-encoded)."""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    result: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
    if is_error:
        result["isError"] = True
    return result


class FakeMcpServer:
    """Stateful stand-in for TREK's ``/mcp`` endpoint.

    Tool results come from the captured fixtures. ``queue(method, **kwargs)``
    overrides the next response for a JSON-RPC method (or ``"delete"``).
    """

    def __init__(self, mock: AiohttpClientMocker, url: str = MCP_URL) -> None:
        self._mock = mock
        self.url = url
        self.tools: dict[str, Any] = {
            name: tool_result(name)
            for name in (
                "list_trips",
                "get_trip_summary",
                "get_atlas_stats",
                "list_bucket_list",
                "get_unread_notification_count",
            )
        }
        self.active: set[str] = set()
        self.sessions_created = 0
        self.session_header = True
        self.payloads: list[dict[str, Any]] = []
        self.headers: list[dict[str, str]] = []
        self.deleted: list[str | None] = []
        self._queued: dict[str, list[dict[str, Any]]] = {}
        mock.post(url, side_effect=self.handle)
        mock.delete(url, side_effect=self.handle)

    def queue(self, method: str, **kwargs: Any) -> None:
        """Return ``kwargs`` as the next response to ``method``."""
        self._queued.setdefault(method, []).append(kwargs)

    def calls(self, method: str) -> list[dict[str, Any]]:
        """Payloads received for a JSON-RPC method."""
        return [p for p in self.payloads if p.get("method") == method]

    def _respond(self, method: str, url: YURL, **kwargs: Any) -> Any:
        return AiohttpClientMockResponse(method=method, url=url, **kwargs)

    async def handle(self, method: str, url: YURL, data: Any) -> Any:
        headers = dict(self._mock.mock_calls[-1][3] or {})
        self.headers.append(headers)
        session_id = headers.get("Mcp-Session-Id")
        if method.lower() == "delete":
            self.deleted.append(session_id)
            if queued := self._queued.get("delete"):
                return self._respond(method, url, **queued.pop(0))
            self.active.discard(session_id or "")
            return self._respond(method, url, status=200)
        self.payloads.append(data)
        rpc = data["method"]
        if queued := self._queued.get(rpc):
            kwargs = queued.pop(0)
            if callable(kwargs.get("text")):
                kwargs = {**kwargs, "text": kwargs["text"](data)}
            return self._respond(method, url, **kwargs)
        if rpc == "initialize":
            self.sessions_created += 1
            new_id = f"session-{self.sessions_created}"
            self.active.add(new_id)
            init = load("mcp_initialize")
            resp_headers = dict(SSE_HEADERS)
            if self.session_header:
                resp_headers["Mcp-Session-Id"] = new_id
            return self._respond(
                method,
                url,
                text=sse({**init, "id": data["id"]}),
                headers=resp_headers,
            )
        if self.session_header and session_id not in self.active:
            return self._respond(method, url, **captured("error_mcp_unknown_session"))
        if rpc == "notifications/initialized":
            return self._respond(method, url, status=202)
        name = data["params"]["name"]
        result = self.tools.get(name) or text_result(
            f"MCP error -32602: Tool {name} not found", is_error=True
        )
        return self._respond(
            method,
            url,
            text=sse({"result": result, "jsonrpc": "2.0", "id": data["id"]}),
            headers=SSE_HEADERS,
        )


@pytest.fixture
async def session(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> AsyncGenerator[ClientSession]:
    """An aiohttp session routed through ``aioclient_mock``."""
    client_session = aioclient_mock.create_session(hass.loop)
    yield client_session
    await client_session.close()


@pytest.fixture
def mcp_server(aioclient_mock: AiohttpClientMocker) -> FakeMcpServer:
    """A fake ``/mcp`` endpoint on :data:`URL`."""
    return FakeMcpServer(aioclient_mock)


async def token_provider() -> str:
    """Token provider used by the MCP tests."""
    return ACCESS_TOKEN
