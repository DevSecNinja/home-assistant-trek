"""Typed helpers shared by the TREK transports: HTTP plumbing and parsing.

Parsing is lenient for optional fields (missing, ``None`` or malformed values
become ``None``) and strict for required ones, which raise
:class:`TrekResponseError`.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

import aiohttp
from yarl import URL

from .errors import (
    TrekConnectionError,
    TrekDNSError,
    TrekNotTrekError,
    TrekRateLimitError,
    TrekResponseError,
    TrekServerError,
    TrekSSLError,
    TrekTimeoutError,
)
from .models import BucketItem, Trip

USER_AGENT = "HomeAssistant-TREK"
# Generous for any TREK payload; keeps a hostile server from exhausting memory.
MAX_RESPONSE_BYTES = 10 * 1024 * 1024

type JsonObject = dict[str, Any]


@dataclass(frozen=True, slots=True)
class RawResponse:
    """A fully read HTTP response."""

    status: int
    headers: Mapping[str, str]
    body: bytes

    @property
    def content_type(self) -> str:
        """Lower-case media type without parameters."""
        value = self.headers.get("Content-Type") or ""
        return value.split(";", 1)[0].strip().lower()

    @property
    def is_json(self) -> bool:
        """Whether the server declared a JSON body."""
        return "json" in self.content_type

    def json(self) -> Any:
        """Decode the body; non-JSON means the server is not TREK."""
        if not self.is_json:
            raise TrekNotTrekError(
                f"Expected JSON, got {self.content_type or 'no content type'}"
            )
        try:
            return json.loads(self.body)
        except ValueError as err:
            raise TrekNotTrekError("Response body is not valid JSON") from err

    def json_or_none(self) -> Any:
        """Decode a JSON body, or return ``None`` when there is none."""
        try:
            return self.json()
        except TrekNotTrekError:
            return None

    def error_field(self, key: str = "error") -> str | None:
        """Return a string field of a JSON error body, if present."""
        body = self.json_or_none()
        if isinstance(body, dict) and isinstance(value := body.get(key), str):
            return value
        return None


async def async_request(
    session: aiohttp.ClientSession,
    method: str,
    url: str,
    *,
    request_timeout: float,
    headers: Mapping[str, str] | None = None,
    json_body: Any = None,
    form: Mapping[str, str] | None = None,
) -> RawResponse:
    """Send a request and read the response; network problems are wrapped."""
    all_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    try:
        async with session.request(
            method,
            url,
            headers=all_headers,
            json=json_body,
            data=form,
            timeout=aiohttp.ClientTimeout(total=request_timeout),
        ) as resp:
            chunks: list[bytes] = []
            size = 0
            async for chunk in resp.content.iter_chunked(64 * 1024):
                size += len(chunk)
                if size > MAX_RESPONSE_BYTES:
                    raise TrekResponseError(
                        f"Response from {url} exceeds {MAX_RESPONSE_BYTES} bytes"
                    )
                chunks.append(chunk)
            return RawResponse(resp.status, resp.headers, b"".join(chunks))
    except TimeoutError as err:
        raise TrekTimeoutError(
            f"Timeout talking to {url}", host=URL(url).host or ""
        ) from err
    except aiohttp.ClientConnectorDNSError as err:
        raise TrekDNSError(
            f"Cannot resolve {err.host}", host=err.host, detail=_os_detail(err)
        ) from err
    except aiohttp.ClientConnectorCertificateError as err:
        cert_err = err.certificate_error
        detail = getattr(cert_err, "verify_message", None) or str(cert_err)
        raise TrekSSLError(
            f"Certificate of {err.host} not trusted: {detail}",
            host=err.host,
            detail=detail,
        ) from err
    except aiohttp.ClientSSLError as err:
        raise TrekSSLError(
            f"TLS error talking to {url}: {err}",
            host=err.host,
            detail=_os_detail(err),
        ) from err
    except aiohttp.ClientConnectorError as err:
        raise TrekConnectionError(
            f"Error talking to {url}: {err}", host=err.host, detail=_os_detail(err)
        ) from err
    except aiohttp.ClientError as err:
        raise TrekConnectionError(
            f"Error talking to {url}: {err}",
            host=URL(url).host or "",
            detail=str(err) or type(err).__name__,
        ) from err


def _os_detail(err: aiohttp.ClientConnectorError) -> str:
    """Return the operating system's text for a failed connection."""
    return err.os_error.strerror or str(err.os_error) or type(err).__name__


def raise_for_transient(resp: RawResponse) -> None:
    """Raise for rate limiting and server errors, common to every endpoint."""
    if resp.status == 429:
        raise TrekRateLimitError(
            resp.error_field() or "TREK rate limit exceeded",
            retry_after=retry_after(resp.headers),
        )
    if resp.status >= 500:
        raise TrekServerError(f"TREK returned HTTP {resp.status}", status=resp.status)


def retry_after(headers: Mapping[str, str]) -> float | None:
    """Seconds to wait from ``Retry-After`` or ``RateLimit-Reset``, if numeric."""
    for name in ("Retry-After", "RateLimit-Reset"):
        if (value := opt_float(headers.get(name))) is not None:
            return value
    return None


def as_object(value: Any, what: str) -> JsonObject:
    """Require a JSON object."""
    if not isinstance(value, dict):
        raise TrekResponseError(f"Expected an object for {what}")
    return value


def as_list(value: Any, what: str) -> list[Any]:
    """Require a JSON array; ``None`` is treated as empty."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise TrekResponseError(f"Expected a list for {what}")
    return value


def objects(value: Any, what: str) -> list[JsonObject]:
    """Require a list and keep only its object entries."""
    return [item for item in as_list(value, what) if isinstance(item, dict)]


def req_int(data: Mapping[str, Any], key: str) -> int:
    """Required integer field."""
    if (value := opt_int(data.get(key))) is None:
        raise TrekResponseError(f"Missing or invalid integer field {key!r}")
    return value


def req_str(data: Mapping[str, Any], key: str) -> str:
    """Required string field."""
    if not isinstance(value := data.get(key), str):
        raise TrekResponseError(f"Missing or invalid string field {key!r}")
    return value


def opt_str(value: Any) -> str | None:
    """Optional string; empty strings and other types become ``None``."""
    return value if isinstance(value, str) and value else None


def opt_int(value: Any) -> int | None:
    """Optional integer; accepts integral floats and numeric strings."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def opt_float(value: Any) -> float | None:
    """Optional number; accepts numeric strings."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def num(value: Any) -> float:
    """Number defaulting to 0 when missing or malformed."""
    return opt_float(value) or 0.0


def count(value: Any) -> int:
    """Integer count, or the length of a list, defaulting to 0."""
    if isinstance(value, list):
        return len(value)
    return opt_int(value) or 0


def flag(value: Any) -> bool:
    """TREK booleans arrive as ``true``/``false`` or ``0``/``1``."""
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes")
    return bool(value)


def opt_date(value: Any) -> date | None:
    """``YYYY-MM-DD`` (a time part is ignored)."""
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def opt_time(value: Any) -> time | None:
    """``HH:MM`` or ``HH:MM:SS``."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return time.fromisoformat(value.strip())
    except ValueError:
        return None


def opt_date_or_datetime(value: Any) -> datetime | date | None:
    """A date-only ``YYYY-MM-DD`` or a naive ``YYYY-MM-DDTHH:MM[:SS]``."""
    if not isinstance(value, str) or not (text := value.strip()):
        return None
    try:
        if len(text) == 10:
            return date.fromisoformat(text)
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def parse_trip(data: Mapping[str, Any]) -> Trip:
    """A trip from ``/api/v1`` (``archived``) or MCP (``is_archived``)."""
    return Trip(
        id=req_int(data, "id"),
        title=req_str(data, "title"),
        description=opt_str(data.get("description")),
        start_date=opt_date(data.get("start_date")),
        end_date=opt_date(data.get("end_date")),
        currency=opt_str(data.get("currency")),
        archived=flag(data.get("archived", data.get("is_archived"))),
    )


def parse_bucket_list(payload: Any) -> list[BucketItem]:
    """``{items: [{name, country_code, target_date}]}`` from either transport."""
    items = objects(as_object(payload, "bucket list").get("items"), "items")
    return [
        BucketItem(
            name=req_str(item, "name"),
            country_code=opt_str(item.get("country_code")),
            target=opt_str(item.get("target_date")),
        )
        for item in items
    ]
