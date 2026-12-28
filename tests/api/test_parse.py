"""Tests for the parsing helpers (``api/_parse.py``)."""

from __future__ import annotations

import ssl
from datetime import date, datetime, time
from typing import Any

import aiohttp
import pytest
from aiohttp import ClientSession
from aiohttp.client_reqrep import ConnectionKey
from multidict import CIMultiDict
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.trek.api import (
    TrekConnectionError,
    TrekDNSError,
    TrekNotTrekError,
    TrekResponseError,
    TrekServerError,
    TrekSSLError,
    TrekTimeoutError,
    _parse,
)
from custom_components.trek.api._parse import (
    RawResponse,
    as_list,
    as_object,
    async_request,
    count,
    flag,
    num,
    opt_date,
    opt_date_or_datetime,
    opt_float,
    opt_int,
    opt_str,
    opt_time,
    parse_trip,
    raise_for_transient,
    req_int,
    req_str,
    retry_after,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-12-26", date(2026, 12, 26)),
        ("2026-12-26T07:05", datetime(2026, 12, 26, 7, 5)),
        ("2026-12-26 07:05:30", datetime(2026, 12, 26, 7, 5, 30)),
        (" 2026-12-26T23:59 ", datetime(2026, 12, 26, 23, 59)),
        ("2026-02-30", None),
        ("2026-12-26T25:00", None),
        ("soon", None),
        ("", None),
        (None, None),
        (20261226, None),
    ],
)
def test_opt_date_or_datetime(value: Any, expected: Any) -> None:
    result = opt_date_or_datetime(value)
    assert result == expected
    assert isinstance(result, datetime) == isinstance(expected, datetime)
    if isinstance(result, datetime):
        assert result.tzinfo is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-12-26", date(2026, 12, 26)),
        ("2026-12-26 11:56:29", date(2026, 12, 26)),
        ("2026-13-01", None),
        ("2026-12", None),
        (None, None),
        (5, None),
    ],
)
def test_opt_date(value: Any, expected: date | None) -> None:
    assert opt_date(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("15:00", time(15, 0)),
        ("09:30:15", time(9, 30, 15)),
        ("25:00", None),
        ("noon", None),
        ("", None),
        (None, None),
        (900, None),
    ],
)
def test_opt_time(value: Any, expected: time | None) -> None:
    assert opt_time(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, False),
        (1, True),
        (True, True),
        (False, False),
        (None, False),
        ("1", True),
        (" TRUE ", True),
        ("yes", True),
        ("0", False),
        ("false", False),
    ],
)
def test_flag(value: Any, expected: bool) -> None:
    assert flag(value) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (3, 3),
        (3.0, 3),
        (3.5, None),
        (" 42 ", 42),
        ("4x", None),
        (True, None),
        (None, None),
        ([1], None),
    ],
)
def test_opt_int(value: Any, expected: int | None) -> None:
    assert opt_int(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (3, 3.0),
        (2.5, 2.5),
        ("1.25", 1.25),
        ("n/a", None),
        (False, None),
        (None, None),
        ({}, None),
    ],
)
def test_opt_float(value: Any, expected: float | None) -> None:
    assert opt_float(value) == expected


def test_numbers_and_counts() -> None:
    assert num(None) == 0.0
    assert num("7.5") == 7.5
    assert count(["a", "b"]) == 2
    assert count("3") == 3
    assert count(None) == 0
    assert opt_str("") is None
    assert opt_str(5) is None
    assert opt_str("x") == "x"


def test_required_fields() -> None:
    assert req_int({"id": "12"}, "id") == 12
    assert req_str({"t": ""}, "t") == ""
    with pytest.raises(TrekResponseError, match="'id'"):
        req_int({"id": "x"}, "id")
    with pytest.raises(TrekResponseError, match="'title'"):
        req_str({"title": None}, "title")
    with pytest.raises(TrekResponseError):
        as_object([], "thing")
    with pytest.raises(TrekResponseError):
        as_list({}, "things")
    assert as_list(None, "things") == []


def test_parse_trip_tolerates_unknown_fields() -> None:
    trip = parse_trip(
        {
            "id": 1,
            "title": "T",
            "description": "",
            "start_date": "bad",
            "end_date": None,
            "currency": 5,
            "is_archived": "1",
            "brand_new_field": [1, 2],
        }
    )
    assert trip.description is None
    assert trip.start_date is None
    assert trip.currency is None
    assert trip.archived is True


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"Retry-After": "30"}, 30.0),
        ({"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT", "RateLimit-Reset": "5"}, 5.0),
        ({"Retry-After": "soon"}, None),
        ({}, None),
    ],
)
def test_retry_after(headers: dict[str, str], expected: float | None) -> None:
    assert retry_after(CIMultiDict(headers)) == expected


def test_raw_response() -> None:
    resp = RawResponse(
        200, CIMultiDict({"content-type": "Application/JSON; x=y"}), b"[]"
    )
    assert resp.content_type == "application/json"
    assert resp.json() == []
    assert resp.error_field() is None

    bad = RawResponse(200, CIMultiDict({"Content-Type": "application/json"}), b"{")
    with pytest.raises(TrekNotTrekError, match="valid JSON"):
        bad.json()
    assert bad.json_or_none() is None

    untyped = RawResponse(200, CIMultiDict(), b"{}")
    assert untyped.content_type == ""
    with pytest.raises(TrekNotTrekError, match="no content type"):
        untyped.json()

    error = RawResponse(
        400, CIMultiDict({"Content-Type": "application/json"}), b'{"error": 5}'
    )
    assert error.error_field() is None


async def test_async_request_caps_response_size(
    session: ClientSession,
    aioclient_mock: AiohttpClientMocker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_parse, "MAX_RESPONSE_BYTES", 8)
    aioclient_mock.get("https://trek.example.com/fits", text="12345678")
    aioclient_mock.get("https://trek.example.com/huge", text="123456789")

    resp = await async_request(
        session, "GET", "https://trek.example.com/fits", request_timeout=5
    )
    assert resp.body == b"12345678"
    with pytest.raises(TrekResponseError, match="exceeds 8 bytes"):
        await async_request(
            session, "GET", "https://trek.example.com/huge", request_timeout=5
        )


_KEY = ConnectionKey("trek.lan", 443, True, True, None, None, None)


def _cert_error() -> ssl.SSLCertVerificationError:
    err = ssl.SSLCertVerificationError(1, "certificate verify failed")
    err.verify_message = "self-signed certificate"
    return err


@pytest.mark.parametrize(
    ("exc", "error_type", "host", "detail"),
    [
        (
            aiohttp.ClientConnectorDNSError(
                _KEY, OSError(-2, "Name or service not known")
            ),
            TrekDNSError,
            "trek.lan",
            "Name or service not known",
        ),
        (
            aiohttp.ClientConnectorCertificateError(_KEY, _cert_error()),
            TrekSSLError,
            "trek.lan",
            "self-signed certificate",
        ),
        (
            aiohttp.ClientConnectorSSLError(_KEY, OSError(1, "wrong version number")),
            TrekSSLError,
            "trek.lan",
            "wrong version number",
        ),
        (
            aiohttp.ClientConnectorError(
                _KEY, ConnectionRefusedError(111, "Connection refused")
            ),
            TrekConnectionError,
            "trek.lan",
            "Connection refused",
        ),
        (
            aiohttp.ServerDisconnectedError(),
            TrekConnectionError,
            "trek.example.com",
            "Server disconnected",
        ),
        (aiohttp.ClientError(), TrekConnectionError, "trek.example.com", "ClientError"),
        (TimeoutError(), TrekTimeoutError, "trek.example.com", ""),
    ],
)
async def test_async_request_classifies_network_errors(
    session: ClientSession,
    aioclient_mock: AiohttpClientMocker,
    exc: Exception,
    error_type: type[TrekConnectionError],
    host: str,
    detail: str,
) -> None:
    aioclient_mock.get("https://trek.example.com/x", exc=exc)
    with pytest.raises(error_type) as info:
        await async_request(
            session, "GET", "https://trek.example.com/x", request_timeout=5
        )
    assert type(info.value) is error_type
    assert (info.value.host, info.value.detail) == (host, detail)


def test_server_errors_keep_the_status() -> None:
    resp = RawResponse(502, CIMultiDict(), b"")
    with pytest.raises(TrekServerError) as info:
        raise_for_transient(resp)
    assert (info.value.status, info.value.detail) == (502, "HTTP 502")
