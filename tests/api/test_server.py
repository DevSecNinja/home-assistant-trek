"""Tests for TREK version detection (``api/server.py``)."""

from __future__ import annotations

from typing import Any

import pytest
from aiohttp import ClientError, ClientSession
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.trek.api import TrekUnsupportedVersionError
from custom_components.trek.api.server import async_get_server_version, parse_version

from .conftest import JSON_HEADERS, URL, captured, load, ok

APP_CONFIG = f"{URL}/api/auth/app-config"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("5.3.1", (5, 3, 1)),
        ("v5.4.0-beta.1", (5, 4, 0)),
        (" 6.0 ", (6, 0, 0)),
        ("5.3.1+build.7", (5, 3, 1)),
        ("10.20.30.40", (10, 20, 30)),
        ("five", None),
        ("5", None),
        ("5.3.1beta", None),
        ("", None),
        (531, None),
        (None, None),
    ],
)
def test_parse_version(value: Any, expected: tuple[int, int, int] | None) -> None:
    assert parse_version(value) == expected


async def test_detects_version(
    session: ClientSession, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(APP_CONFIG, **ok(load("app_config")))

    assert await async_get_server_version(session, f"{URL}/") == "5.3.1"
    _, url, _, headers = aioclient_mock.mock_calls[0]
    assert str(url) == APP_CONFIG
    assert headers["User-Agent"] == "HomeAssistant-TREK"
    assert "Authorization" not in headers


@pytest.mark.parametrize("version", ["5.3.1", "5.3.1-beta.1", "5.4.0-rc.2", "v6.0"])
async def test_supported_versions(
    session: ClientSession, aioclient_mock: AiohttpClientMocker, version: str
) -> None:
    aioclient_mock.get(APP_CONFIG, **ok({"version": f" {version} "}))
    assert await async_get_server_version(session, URL) == version


@pytest.mark.parametrize("version", ["5.3.0", "5.2.99-beta.1", "4.9", "v1.0.0"])
async def test_unsupported_versions(
    session: ClientSession, aioclient_mock: AiohttpClientMocker, version: str
) -> None:
    aioclient_mock.get(APP_CONFIG, **ok({"version": version}))
    with pytest.raises(TrekUnsupportedVersionError) as err:
        await async_get_server_version(session, URL)
    assert err.value.args == (version,)


@pytest.mark.parametrize(
    "response",
    [
        ok({"setup_complete": True}),
        ok({"version": None}),
        ok({"version": 5}),
        ok({"version": "latest"}),
        ok(["5.3.1"]),
        ok({"version": "1.0.0"}, 500),
        ok({"version": "1.0.0"}, 404),
        {"status": 200, "headers": JSON_HEADERS, "text": "<html>"},
        captured("error_unknown_v1_path"),
        captured("error_rate_limited"),
        {"exc": ClientError()},
        {"exc": TimeoutError()},
    ],
)
async def test_unknown_version_is_ignored(
    session: ClientSession,
    aioclient_mock: AiohttpClientMocker,
    response: dict[str, Any],
) -> None:
    aioclient_mock.get(APP_CONFIG, **response)
    assert await async_get_server_version(session, URL, request_timeout=1) is None
