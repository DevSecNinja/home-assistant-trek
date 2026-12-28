"""Which TREK scopes the integration asks for, and what each one feeds.

This is the single map between scopes and features. OAuth and machine clients
use TREK's OAuth scopes (``group:read``); API keys use the ``/api/v1`` key
scopes. A scope is *required* when the integration cannot work without it and
*optional* when it only feeds some entities. Missing optional scopes are
reported to the user, and the entities they feed are not created.

The requested OAuth scopes are read from :data:`.const.OAUTH_SCOPES` on every
call, so a scope added in a later version shows up as missing on existing
entries until the user signs in again.

The ``missing_scopes_*`` and ``reauth_scopes_*`` steps and the repair issue
explain this map to users in their translations; keep them in sync.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum
from typing import Final

from . import const
from .api import AuthKind


class Feature(StrEnum):
    """A group of entities that depends on one optional scope."""

    BOOKINGS = "bookings"
    STAYS = "stays"
    STATS = "stats"
    BUCKET_LIST = "bucket_list"
    BUDGET = "budget"
    PACKING = "packing"
    TODOS = "todos"
    NOTIFICATIONS = "notifications"


REQUIRED_OAUTH_SCOPES: Final = ("trips:read",)

# OAuth (authorization code and client credentials) scope -> features.
OAUTH_SCOPE_FEATURES: Final[Mapping[str, tuple[Feature, ...]]] = {
    "trips:read": (),
    # TREK's get_trip_summary does not gate anything on places:read.
    "places:read": (),
    "reservations:read": (Feature.BOOKINGS,),
    "budget:read": (Feature.BUDGET,),
    "packing:read": (Feature.PACKING,),
    "todos:read": (Feature.TODOS,),
    "atlas:read": (Feature.STATS, Feature.BUCKET_LIST),
    "notifications:read": (Feature.NOTIFICATIONS,),
}

# Optional API key scope -> features. ``trips`` and ``stats`` are required.
API_KEY_SCOPE_FEATURES: Final[Mapping[str, tuple[Feature, ...]]] = {
    "reservations": (Feature.BOOKINGS,),
    "accommodations": (Feature.STAYS,),
    "bucket-list": (Feature.BUCKET_LIST,),
}

# Feature -> keys of the entities (sensors and to-do lists) that only show
# data of that feature. Entities that are only partly affected, such as the
# calendar or the departure and return sensors, are not listed.
FEATURE_ENTITIES: Final[Mapping[Feature, tuple[str, ...]]] = {
    Feature.BOOKINGS: ("next_reservation", "next_reservation_start"),
    Feature.STAYS: (),
    Feature.STATS: (
        "total_trips",
        "countries_visited",
        "cities_visited",
        "places_visited",
        "days_travelled",
        "distance_travelled",
    ),
    Feature.BUCKET_LIST: ("bucket_list",),
    Feature.BUDGET: ("trip_budget",),
    Feature.PACKING: ("packing_progress", "packing"),
    Feature.TODOS: ("open_todos", "todos"),
    Feature.NOTIFICATIONS: ("unread_notifications",),
}


def oauth_scopes() -> tuple[str, ...]:
    """Return the OAuth scopes this version requests."""
    return tuple(const.OAUTH_SCOPES)


def required_scopes(auth_kind: AuthKind) -> tuple[str, ...]:
    """Return the scopes without which the integration cannot work."""
    if auth_kind is AuthKind.API_KEY:
        return tuple(const.REQUIRED_API_KEY_SCOPES)
    return REQUIRED_OAUTH_SCOPES


def optional_scopes(auth_kind: AuthKind) -> tuple[str, ...]:
    """Return the scopes that feed only some entities."""
    if auth_kind is AuthKind.API_KEY:
        return tuple(API_KEY_SCOPE_FEATURES)
    required = required_scopes(auth_kind)
    return tuple(scope for scope in oauth_scopes() if scope not in required)


def parse_scope(value: object) -> frozenset[str] | None:
    """Parse an OAuth ``scope`` value; ``None`` means the scopes are unknown."""
    if isinstance(value, str):
        return frozenset(value.split())
    if isinstance(value, list | tuple | set | frozenset):
        return frozenset(str(item) for item in value)
    return None


def is_granted(scope: str, granted: frozenset[str] | None) -> bool:
    """Return whether ``granted`` covers ``scope``.

    Unknown scopes count as granted. As in TREK, ``group:write`` implies
    ``group:read`` and any ``trips:*`` scope lets a client read trips.
    """
    if granted is None or scope in granted:
        return True
    group, sep, level = scope.partition(":")
    if not sep or level != "read":
        return False
    if f"{group}:write" in granted:
        return True
    return group == "trips" and any(s.startswith("trips:") for s in granted)


def missing_required_scopes(
    auth_kind: AuthKind, granted: frozenset[str] | None
) -> tuple[str, ...]:
    """Return the required scopes ``granted`` lacks."""
    return tuple(s for s in required_scopes(auth_kind) if not is_granted(s, granted))


def missing_scopes(
    auth_kind: AuthKind, granted: frozenset[str] | None
) -> tuple[str, ...]:
    """Return the optional scopes ``granted`` lacks, in request order."""
    return tuple(s for s in optional_scopes(auth_kind) if not is_granted(s, granted))


def _scope_features(auth_kind: AuthKind, scope: str) -> tuple[Feature, ...]:
    mapping = (
        API_KEY_SCOPE_FEATURES
        if auth_kind is AuthKind.API_KEY
        else OAUTH_SCOPE_FEATURES
    )
    return mapping.get(scope, ())


def blocked_features(auth_kind: AuthKind, missing: Iterable[str]) -> frozenset[Feature]:
    """Return the features that cannot work without the ``missing`` scopes."""
    return frozenset(
        feature for scope in missing for feature in _scope_features(auth_kind, scope)
    )


def blocked_entity_keys(features: Iterable[Feature]) -> frozenset[str]:
    """Return the keys of the entities fed only by the given features."""
    return frozenset(key for feature in features for key in FEATURE_ENTITIES[feature])
