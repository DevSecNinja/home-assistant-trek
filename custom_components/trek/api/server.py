"""Best-effort detection of the TREK server version."""

from __future__ import annotations

import re

import aiohttp

from ..const import MIN_TREK_VERSION
from ._parse import async_request
from .errors import TrekError, TrekUnsupportedVersionError

_VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)(?:\.(\d+))?(?:\.\d+)*(?:[-+~ ].*)?$")
_MINIMUM = tuple(int(part) for part in MIN_TREK_VERSION.split("."))


def parse_version(value: object) -> tuple[int, int, int] | None:
    """Return ``(major, minor, patch)``; suffixes like ``-beta.1`` are ignored."""
    if not isinstance(value, str) or not (match := _VERSION_RE.match(value.strip())):
        return None
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch or 0)


async def async_get_server_version(
    session: aiohttp.ClientSession, url: str, *, request_timeout: float = 30.0
) -> str | None:
    """Read the version from the anonymous ``/api/auth/app-config``.

    Returns ``None`` when it cannot be determined; setup must not fail on
    that. Raises :class:`TrekUnsupportedVersionError` only for a parsable
    version below ``MIN_TREK_VERSION``. Pre-releases of a release compare
    equal to it.
    """
    try:
        resp = await async_request(
            session,
            "GET",
            f"{url.rstrip('/')}/api/auth/app-config",
            headers={"Accept": "application/json"},
            request_timeout=request_timeout,
        )
    except TrekError:
        return None
    body = resp.json_or_none() if resp.status < 400 else None
    if not isinstance(body, dict):
        return None
    version = body.get("version")
    if not isinstance(version, str) or (parsed := parse_version(version)) is None:
        return None
    if parsed < _MINIMUM:
        raise TrekUnsupportedVersionError(version)
    return version.strip()
