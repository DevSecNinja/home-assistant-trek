"""Constants for the TREK integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "trek"

CONF_AUTH_KIND: Final = "auth_kind"
CONF_ACCOUNT_ID: Final = "account_id"
CONF_OAUTH_CLIENT_ID: Final = "oauth_client_id"
CONF_OAUTH_CLIENT_SECRET: Final = "oauth_client_secret"  # noqa: S105
# Scopes the OAuth client was registered with; signing in again registers a
# new client when ``OAUTH_SCOPES`` has grown beyond them.
CONF_OAUTH_CLIENT_SCOPES: Final = "oauth_client_scopes"

OPT_SCAN_INTERVAL: Final = "scan_interval"
OPT_INCLUDE_ARCHIVED: Final = "include_archived"
OPT_SHOW_UNPLANNED_PLACES: Final = "show_unplanned_places"

DEFAULT_SCAN_INTERVAL_MINUTES: Final = 15
MIN_SCAN_INTERVAL_MINUTES: Final = 5
MAX_SCAN_INTERVAL_MINUTES: Final = 120
DEFAULT_SCAN_INTERVAL: Final = timedelta(minutes=DEFAULT_SCAN_INTERVAL_MINUTES)

MIN_TREK_VERSION: Final = "5.3.1"

# Read-only OAuth scopes requested from TREK's authorization server. Add new
# scopes to ``scopes.OAUTH_SCOPE_FEATURES`` as well; existing entries report
# them as missing until the user signs in again.
OAUTH_SCOPES: Final = (
    "trips:read",
    "places:read",
    "reservations:read",
    "budget:read",
    "packing:read",
    "todos:read",
    "atlas:read",
    "notifications:read",
)

# Scopes of OAuth clients registered before CONF_OAUTH_CLIENT_SCOPES was stored.
LEGACY_OAUTH_CLIENT_SCOPES: Final = (
    "trips:read",
    "places:read",
    "reservations:read",
    "budget:read",
    "packing:read",
    "todos:read",
    "atlas:read",
    "notifications:read",
)

# Scopes an API key needs for the core entities.
REQUIRED_API_KEY_SCOPES: Final = ("trips", "stats")
