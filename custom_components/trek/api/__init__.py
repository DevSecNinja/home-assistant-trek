"""HA-independent TREK API clients.

The coordinator only depends on :class:`TrekClient`. :mod:`.rest` implements it
for API keys against ``/api/v1``; :mod:`.mcp_client` implements it for OAuth
access tokens against ``/mcp``.
"""

from __future__ import annotations

from typing import Protocol

from .errors import (
    TrekAuthError,
    TrekConnectionError,
    TrekDNSError,
    TrekError,
    TrekFeatureUnavailableError,
    TrekNotTrekError,
    TrekPermissionError,
    TrekRateLimitError,
    TrekResponseError,
    TrekServerError,
    TrekSSLError,
    TrekTimeoutError,
    TrekUnsupportedVersionError,
)
from .models import (
    Accommodation,
    AuthKind,
    BucketItem,
    Budget,
    ChecklistItem,
    Day,
    Place,
    Reservation,
    ReservationEndpoint,
    StatsTrip,
    TravelStats,
    TrekAccount,
    Trip,
    TripDetail,
)


class TrekClient(Protocol):
    """Read-only view of one TREK account.

    Implementations raise the errors from :mod:`.errors`:
    ``TrekAuthError`` for rejected credentials, ``TrekPermissionError`` for a
    missing scope, ``TrekRateLimitError`` for HTTP 429,
    ``TrekConnectionError`` for network/5xx problems and
    ``TrekResponseError`` for unparsable payloads.
    """

    @property
    def auth_kind(self) -> AuthKind:
        """Credential type, which also determines available extras."""

    @property
    def supports_extras(self) -> bool:
        """Whether budget, packing, to-dos and notifications can be read."""

    @property
    def supports_transport_points(self) -> bool:
        """Whether bookings come with the coordinates of their endpoints."""

    @property
    def server_version(self) -> str | None:
        """TREK version detected by :meth:`async_validate`, if known."""

    @property
    def granted_scopes(self) -> frozenset[str] | None:
        """Scopes the credentials hold, or ``None`` when unknown.

        OAuth tokens report their scopes; for API keys the REST client probes
        them in :meth:`async_validate` and records any later refusal.
        """

    async def async_validate(self) -> TrekAccount:
        """Check server, version and credentials; return the account.

        Raises ``TrekUnsupportedVersionError`` when the server reports a
        version below ``MIN_TREK_VERSION``; an unknown version is accepted.
        """

    async def async_get_trips(self, *, include_archived: bool = False) -> list[Trip]:
        """Return the trips the account can see."""

    async def async_get_trip_detail(self, trip_id: int) -> TripDetail:
        """Return one trip with itinerary, bookings, stays and extras."""

    async def async_get_stats(self) -> TravelStats:
        """Return lifetime travel statistics."""

    async def async_get_bucket_list(self) -> list[BucketItem]:
        """Return the bucket list."""

    async def async_get_unread_notifications(self) -> int:
        """Return the unread in-app notification count.

        Raises ``TrekFeatureUnavailableError`` when unsupported.
        """

    async def async_close(self) -> None:
        """Release transport resources such as MCP sessions."""


__all__ = [
    "Accommodation",
    "AuthKind",
    "BucketItem",
    "Budget",
    "ChecklistItem",
    "Day",
    "Place",
    "Reservation",
    "ReservationEndpoint",
    "StatsTrip",
    "TravelStats",
    "TrekAccount",
    "TrekAuthError",
    "TrekClient",
    "TrekConnectionError",
    "TrekDNSError",
    "TrekError",
    "TrekFeatureUnavailableError",
    "TrekNotTrekError",
    "TrekPermissionError",
    "TrekRateLimitError",
    "TrekResponseError",
    "TrekSSLError",
    "TrekServerError",
    "TrekTimeoutError",
    "TrekUnsupportedVersionError",
    "Trip",
    "TripDetail",
]
