"""Minimal MCP (streamable HTTP) client for TREK's ``/mcp`` endpoint.

Only what the integration needs: ``initialize``, ``notifications/initialized``
and ``tools/call``. Every tool call is serialised, the ``Mcp-Session-Id`` is
kept across calls and an expired session is re-initialised once.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

from ._parse import (
    JsonObject,
    RawResponse,
    as_object,
    async_request,
    flag,
    objects,
    raise_for_transient,
)
from .errors import (
    TrekAuthError,
    TrekFeatureUnavailableError,
    TrekNotTrekError,
    TrekResponseError,
)

_LOGGER = logging.getLogger(__name__)

PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "home-assistant-trek", "version": "1.0.0"}
ACCEPT = "application/json, text/event-stream"

# TREK reports tools outside the token's scopes as "Tool <name> not found";
# other errors such as "Trip not found or access denied." are real failures.
_TOOL_NOT_FOUND = re.compile(r"\btool \S+ not found\b", re.IGNORECASE)

type TokenProvider = Callable[[], Awaitable[str]]


class _SessionExpiredError(Exception):
    """The server no longer knows our ``Mcp-Session-Id`` (HTTP 404)."""


class TrekMcpSession:
    """One MCP session against ``<url>/mcp``.

    ``token_provider`` is awaited for every request so refreshed OAuth
    tokens are picked up without recreating the session.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        url: str,
        token_provider: TokenProvider,
        *,
        timeout: float = 30.0,
    ) -> None:
        base = url.rstrip("/")
        self._endpoint = base if base.endswith("/mcp") else f"{base}/mcp"
        self._session = session
        self._token_provider = token_provider
        self._timeout = timeout
        self._lock = asyncio.Lock()
        self._initialized = False
        self._session_id: str | None = None
        self._protocol_version = PROTOCOL_VERSION
        self._next_id = 0

    async def call_tool(self, name: str, arguments: JsonObject | None = None) -> Any:
        """Call a tool and return its JSON-decoded text result."""
        params = {"name": name, "arguments": arguments or {}}
        async with self._lock:
            if not self._initialized:
                await self._initialize()
            try:
                result = await self._rpc("tools/call", params)
            except _SessionExpiredError:
                _LOGGER.debug("MCP session expired, re-initialising")
                await self._initialize()
                try:
                    result = await self._rpc("tools/call", params)
                except _SessionExpiredError as err:
                    raise TrekResponseError(
                        "MCP session lost again after re-initialising"
                    ) from err
        return _tool_result(name, result)

    async def close(self) -> None:
        """End the session on the server; errors are ignored."""
        async with self._lock:
            session_id = self._session_id
            if session_id is None:
                self._reset()
                return
            # The DELETE must still carry the negotiated protocol version.
            try:
                await async_request(
                    self._session,
                    "DELETE",
                    self._endpoint,
                    headers=await self._headers(session_id),
                    request_timeout=self._timeout,
                )
            except Exception:
                _LOGGER.debug("Ignoring error while closing MCP session", exc_info=True)
            finally:
                self._reset()

    def _reset(self) -> None:
        self._initialized = False
        self._session_id = None
        self._protocol_version = PROTOCOL_VERSION

    async def _initialize(self) -> None:
        self._reset()
        request_id = self._new_id()
        try:
            resp = await self._post(
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": PROTOCOL_VERSION,
                        "capabilities": {},
                        "clientInfo": CLIENT_INFO,
                    },
                }
            )
            result = _reply(resp, request_id)
            self._session_id = resp.headers.get("Mcp-Session-Id") or None
            if isinstance(version := result.get("protocolVersion"), str) and version:
                self._protocol_version = version
            await self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except _SessionExpiredError as err:
            self._reset()
            raise TrekResponseError("MCP session rejected during initialise") from err
        self._initialized = True

    async def _rpc(self, method: str, params: JsonObject) -> JsonObject:
        request_id = self._new_id()
        resp = await self._post(
            {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
        )
        return _reply(resp, request_id)

    def _new_id(self) -> int:
        self._next_id += 1
        return self._next_id

    async def _headers(self, session_id: str | None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {await self._token_provider()}",
            "Accept": ACCEPT,
            "MCP-Protocol-Version": self._protocol_version,
        }
        if session_id is not None:
            headers["Mcp-Session-Id"] = session_id
        return headers

    async def _post(self, payload: JsonObject) -> RawResponse:
        resp = await async_request(
            self._session,
            "POST",
            self._endpoint,
            headers=await self._headers(self._session_id),
            json_body=payload,
            request_timeout=self._timeout,
        )
        raise_for_transient(resp)
        if resp.status == 404 and self._session_id is not None:
            raise _SessionExpiredError
        if resp.status == 401:
            raise TrekAuthError(_error_message(resp) or "MCP access token rejected")
        if resp.status in (403, 404):
            raise TrekFeatureUnavailableError(
                f"mcp: HTTP {resp.status} {_error_message(resp) or ''}".strip()
            )
        if resp.status >= 400:
            raise TrekResponseError(
                f"MCP HTTP {resp.status}: {_error_message(resp) or 'error'}"
            )
        if resp.content_type == "text/html":
            raise TrekNotTrekError("/mcp returned HTML")
        return resp


def _error_message(resp: RawResponse) -> str | None:
    body = resp.json_or_none()
    if not isinstance(body, dict):
        return None
    error = body.get("error")
    if isinstance(error, dict) and isinstance(message := error.get("message"), str):
        return message
    return error if isinstance(error, str) else None


def decode_messages(body: bytes) -> list[JsonObject]:
    """Decode JSON-RPC messages from an SSE stream or a plain JSON body."""
    text = body.decode("utf-8", errors="replace").strip()
    if not text:
        return []
    if text[0] in "{[":
        payload = _loads(text)
        messages = payload if isinstance(payload, list) else [payload]
    else:
        messages = _sse_messages(text)
    return [m for m in messages if isinstance(m, dict)]


def _sse_messages(text: str) -> list[Any]:
    messages: list[Any] = []
    event = "message"
    data: list[str] = []
    for line in [*text.splitlines(), ""]:
        if not line:
            if data and event == "message":
                messages.append(_loads("\n".join(data)))
            event, data = "message", []
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if field == "event":
            event = value or "message"
        elif field == "data":
            data.append(value)
    return messages


def _loads(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError as err:
        raise TrekResponseError("MCP response is not valid JSON") from err


def _reply(resp: RawResponse, request_id: int) -> JsonObject:
    for message in decode_messages(resp.body):
        if message.get("id") != request_id:
            continue
        if (error := message.get("error")) is not None:
            detail = error.get("message") if isinstance(error, dict) else error
            raise TrekResponseError(f"MCP error: {detail}")
        return as_object(message.get("result"), "MCP result")
    raise TrekResponseError("MCP response did not contain a reply")


def _tool_result(name: str, result: JsonObject) -> Any:
    text = next(
        (
            c["text"]
            for c in objects(result.get("content"), "content")
            if isinstance(c.get("text"), str)
        ),
        None,
    )
    if flag(result.get("isError")):
        message = text or "unknown error"
        if _TOOL_NOT_FOUND.search(message):
            raise TrekFeatureUnavailableError(f"MCP tool {name}: {message}")
        raise TrekResponseError(f"MCP tool {name} failed: {message}")
    if text is None:
        raise TrekResponseError(f"MCP tool {name} returned no text content")
    return _loads(text)
