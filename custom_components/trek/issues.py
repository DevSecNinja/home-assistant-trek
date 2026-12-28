"""Repair issue for scopes the TREK credentials lack."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

ISSUE_MISSING_SCOPES = "missing_scopes"
# Reauth data keys set by the fix flow: why, and which scopes are missing.
REAUTH_REASON = "reauth_reason"
REAUTH_MISSING = "missing_scopes"


def missing_scopes_issue_id(entry_id: str) -> str:
    """Return the ID of an entry's missing scopes issue."""
    return f"{ISSUE_MISSING_SCOPES}_{entry_id}"


def scope_placeholders(missing: tuple[str, ...]) -> dict[str, str]:
    """Return the ``scopes`` placeholder.

    Placeholders are not translated for the viewer, so they hold only scope
    names; the translations explain what each scope is for.
    """
    return {"scopes": ", ".join(missing)}


def async_sync_missing_scopes_issue(
    hass: HomeAssistant, entry: ConfigEntry, missing: tuple[str, ...]
) -> None:
    """Create, update or delete the entry's missing scopes issue."""
    issue_id = missing_scopes_issue_id(entry.entry_id)
    if not missing:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=True,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_MISSING_SCOPES,
        translation_placeholders={
            "title": entry.title,
            **scope_placeholders(missing),
        },
        data={"entry_id": entry.entry_id, "missing": " ".join(missing)},
    )
