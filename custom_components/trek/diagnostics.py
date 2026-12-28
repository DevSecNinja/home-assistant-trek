"""Diagnostics for TREK.

Only counts, dates, feature flags and scope names are reported. Trip titles, notes,
descriptions, booking details and account e-mail addresses stay out.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import REDACTED, async_redact_data
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant

from .api import TripDetail
from .const import CONF_OAUTH_CLIENT_ID, CONF_OAUTH_CLIENT_SECRET
from .data import TrekConfigEntry, TrekSnapshot

TO_REDACT = {
    CONF_API_KEY,
    "token",
    "access_token",
    "refresh_token",
    "id_token",
    CONF_OAUTH_CLIENT_SECRET,
    CONF_OAUTH_CLIENT_ID,
    "client_id",
    "client_secret",
    "auth_implementation",
    "email",
    "unique_id",
}


def _trip_summary(detail: TripDetail | None) -> dict[str, Any] | None:
    if detail is None:
        return None
    trip = detail.trip
    return {
        "id": trip.id,
        "start_date": trip.start_date.isoformat() if trip.start_date else None,
        "end_date": trip.end_date.isoformat() if trip.end_date else None,
        "archived": trip.archived,
        "days": len(detail.days),
        "reservations": len(detail.reservations),
        "accommodations": len(detail.accommodations),
        "has_budget": detail.budget is not None,
        "packing_items": None if detail.packing is None else len(detail.packing),
        "todo_items": None if detail.todos is None else len(detail.todos),
    }


def _snapshot_summary(snapshot: TrekSnapshot | None) -> dict[str, Any] | None:
    if snapshot is None:
        return None
    return {
        "fetched_at": snapshot.fetched_at.isoformat(),
        "today": snapshot.today.isoformat(),
        "status": snapshot.status.value,
        "trips": len(snapshot.trips),
        "archived_trips": sum(trip.archived for trip in snapshot.trips),
        "current": _trip_summary(snapshot.current),
        "upcoming": _trip_summary(snapshot.upcoming),
        "departure": snapshot.departure.isoformat() if snapshot.departure else None,
        "return": snapshot.return_.isoformat() if snapshot.return_ else None,
        "timed_reservations": len(snapshot.reservations),
        "has_next_reservation": snapshot.next_reservation is not None,
        "has_stats": snapshot.stats is not None,
        "bucket_list_items": (
            None if snapshot.bucket_list is None else len(snapshot.bucket_list)
        ),
        "unread_notifications": snapshot.unread_notifications,
        "unavailable_features": list(snapshot.unavailable_features),
        "granted_scopes": (
            None if snapshot.granted_scopes is None else sorted(snapshot.granted_scopes)
        ),
        "missing_scopes": list(snapshot.missing_scopes),
        "blocked_features": sorted(snapshot.blocked_features),
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: TrekConfigEntry
) -> dict[str, Any]:
    """Return redacted diagnostics for a config entry."""
    runtime = entry.runtime_data
    coordinator = runtime.coordinator
    return {
        "entry": {
            # The title defaults to the account's username, often an e-mail address.
            "title": REDACTED,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "client": {
            "auth_kind": runtime.client.auth_kind.value,
            "server_version": runtime.client.server_version,
            "supports_extras": runtime.client.supports_extras,
            "has_username": runtime.account.username is not None,
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "update_interval_seconds": (
                coordinator.update_interval.total_seconds()
                if coordinator.update_interval
                else None
            ),
        },
        "snapshot": _snapshot_summary(coordinator.data),
    }
