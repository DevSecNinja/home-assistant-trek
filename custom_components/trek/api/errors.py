"""Errors raised by the TREK API clients."""

from __future__ import annotations


class TrekError(Exception):
    """Base class for all TREK client errors."""


class TrekConnectionError(TrekError):
    """TREK could not be reached or returned an unexpected server error.

    ``host`` is the host that was contacted and ``detail`` a short cause, for
    example the operating system's error text; both may be empty.
    """

    def __init__(self, message: str, *, host: str = "", detail: str = "") -> None:
        super().__init__(message)
        self.host = host
        self.detail = detail


class TrekDNSError(TrekConnectionError):
    """The host name of the TREK server could not be resolved."""


class TrekSSLError(TrekConnectionError):
    """The TLS handshake or certificate verification failed."""


class TrekTimeoutError(TrekConnectionError):
    """TREK did not answer in time."""


class TrekServerError(TrekConnectionError):
    """TREK, or a proxy in front of it, answered with an HTTP 5xx status."""

    def __init__(self, message: str, *, status: int) -> None:
        super().__init__(message, detail=f"HTTP {status}")
        self.status = status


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
