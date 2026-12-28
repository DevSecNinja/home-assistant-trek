"""Fix flow for the missing scopes repair issue (see :mod:`.issues`)."""

from __future__ import annotations

from typing import Any

import probatio as vol
from homeassistant.components.repairs import RepairsFlow, RepairsFlowResult
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .api import AuthKind
from .const import CONF_AUTH_KIND, DOMAIN
from .issues import ISSUE_MISSING_SCOPES, REAUTH_MISSING, REAUTH_REASON


class MissingScopesRepairFlow(RepairsFlow):
    """Explain how to grant the missing scopes, then start reauthentication."""

    def __init__(self, entry: ConfigEntry, missing: list[str]) -> None:
        """Initialise the flow for one entry and its missing scopes."""
        self._entry = entry
        self._missing = missing

    async def async_step_init(
        self, user_input: dict[str, str] | None = None
    ) -> RepairsFlowResult:
        """Show the instructions for the entry's credential type."""
        auth_kind = AuthKind(self._entry.data[CONF_AUTH_KIND])
        return await self._async_confirm(auth_kind.value, None)

    async def async_step_oauth(
        self, user_input: dict[str, str] | None = None
    ) -> RepairsFlowResult:
        """Sign in again and allow the scopes on TREK's consent page."""
        return await self._async_confirm("oauth", user_input)

    async def async_step_api_key(
        self, user_input: dict[str, str] | None = None
    ) -> RepairsFlowResult:
        """Enter an API key that has the scopes."""
        return await self._async_confirm("api_key", user_input)

    async def async_step_client_credentials(
        self, user_input: dict[str, str] | None = None
    ) -> RepairsFlowResult:
        """Enter a machine client that has the scopes."""
        return await self._async_confirm("client_credentials", user_input)

    async def _async_confirm(
        self, step_id: str, user_input: dict[str, str] | None
    ) -> RepairsFlowResult:
        if user_input is not None:
            self._entry.async_start_reauth(
                self.hass,
                data={
                    REAUTH_REASON: ISSUE_MISSING_SCOPES,
                    REAUTH_MISSING: self._missing,
                },
            )
            return self.async_create_entry(data={})
        issue = ir.async_get(self.hass).async_get_issue(DOMAIN, self.issue_id)
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema({}),
            description_placeholders=issue.translation_placeholders if issue else None,
        )


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None
) -> RepairsFlow:
    """Create the fix flow of a TREK repair issue."""
    data = data or {}
    entry_id = str(data.get("entry_id"))
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None:
        msg = f"Unknown config entry {entry_id}"
        raise ValueError(msg)
    return MissingScopesRepairFlow(entry, str(data.get("missing", "")).split())
