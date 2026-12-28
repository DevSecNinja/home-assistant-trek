"""Errors raised by the TREK API clients."""

from __future__ import annotations


class TrekError(Exception):
    """Base class for all TREK client errors."""


class TrekConnectionError(TrekError):
    """TREK could not be reached or returned an unexpected server error."""


class TrekNotTrekError(TrekError):
    """The server answered, but it is not a TREK instance."""


class TrekUnsupportedVersionError(TrekError):
    """The TREK instance is older than the supported minimum."""


class TrekAuthError(TrekError):
    """The credentials were rejected (HTTP 401 or an invalid OAuth grant)."""


class TrekPermissionError(TrekError):
    """The credentials are valid but lack a required scope (HTTP 403)."""

    def __init__(self, message: str, missing_scopes: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.missing_scopes = missing_scopes


class TrekFeatureUnavailableError(TrekError):
    """An optional TREK feature (add-on, MCP, tool) is disabled or missing."""


class TrekRateLimitError(TrekError):
    """TREK rate-limited the request (HTTP 429)."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class TrekResponseError(TrekError):
    """TREK returned a payload that could not be parsed."""
