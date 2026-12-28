"""Tests for the scope to feature map."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.trek.api import AuthKind
from custom_components.trek.scopes import (
    Feature,
    blocked_entity_keys,
    is_granted,
    missing_required_scopes,
    missing_scopes,
    optional_scopes,
    parse_scope,
)

COMPONENT = Path(__file__).parents[1] / "custom_components" / "trek"


@pytest.mark.parametrize(
    ("scope", "granted", "expected"),
    [
        ("budget:read", None, True),
        ("budget:read", frozenset({"budget:read"}), True),
        ("budget:read", frozenset({"budget:write"}), True),
        ("trips:read", frozenset({"trips:share"}), True),
        ("budget:read", frozenset({"trips:read"}), False),
        ("budget:write", frozenset({"budget:read"}), False),
        ("reservations", frozenset({"trips"}), False),
    ],
)
def test_is_granted(scope: str, granted: frozenset[str] | None, expected: bool) -> None:
    """Write implies read and any trips scope reads trips, as in TREK."""
    assert is_granted(scope, granted) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("trips:read  budget:read", frozenset({"trips:read", "budget:read"})),
        (["trips:read"], frozenset({"trips:read"})),
        (None, None),
        (42, None),
    ],
)
def test_parse_scope(value: object, expected: frozenset[str] | None) -> None:
    """Strings and lists are parsed; anything else means unknown."""
    assert parse_scope(value) == expected


def test_missing_scopes_per_kind() -> None:
    """Each credential type uses its own scope names."""
    assert missing_required_scopes(AuthKind.OAUTH, frozenset({"budget:read"})) == (
        "trips:read",
    )
    assert missing_required_scopes(AuthKind.API_KEY, frozenset({"trips"})) == ("stats",)
    assert missing_scopes(AuthKind.API_KEY, frozenset({"trips", "stats"})) == (
        "reservations",
        "accommodations",
        "bucket-list",
    )
    assert missing_scopes(AuthKind.CLIENT_CREDENTIALS, None) == ()


def test_blocked_entity_keys() -> None:
    """Partly affected features block no entity."""
    assert blocked_entity_keys((Feature.BOOKINGS, Feature.STAYS)) == frozenset(
        {"next_reservation", "next_reservation_start"}
    )


@pytest.mark.parametrize("language", ["strings.json", "translations/nl.json"])
@pytest.mark.parametrize("auth_kind", list(AuthKind))
def test_translations_explain_every_optional_scope(
    language: str, auth_kind: AuthKind
) -> None:
    """Placeholders are not translated, so every text lists the scopes itself."""
    strings = json.loads((COMPONENT / language).read_text(encoding="utf-8"))
    steps = strings["config"]["step"]
    texts = [
        steps[f"missing_scopes_{auth_kind.value}"]["description"],
        steps[f"reauth_scopes_{auth_kind.value}"]["description"],
        strings["issues"]["missing_scopes"]["fix_flow"]["step"][auth_kind.value][
            "description"
        ],
    ]
    for text in texts:
        assert "{features}" not in text
        assert "{scopes}" in text
        for scope in optional_scopes(auth_kind):
            assert f"- {scope}:" in text, (language, auth_kind, scope)
