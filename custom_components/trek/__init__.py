"""The TREK travel planner integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryError,
    ConfigEntryNotReady,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.typing import ConfigType

from .api import (
    TrekAuthError,
    TrekConnectionError,
    TrekError,
    TrekRateLimitError,
    TrekUnsupportedVersionError,
)
from .blueprint_installer import async_install_blueprints
from .client import async_create_client
from .const import DOMAIN, MIN_TREK_VERSION
from .coordinator import TrekCoordinator
from .data import TrekConfigEntry, TrekRuntimeData
from .frontend import async_register_frontend
from .issues import missing_scopes_issue_id

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CALENDAR,
    Platform.GEO_LOCATION,
    Platform.SENSOR,
    Platform.TODO,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the bundled cards and add the blueprints once per run."""
    await async_register_frontend(hass)
    async_install_blueprints(hass)
    return True


def _issue_id(entry: TrekConfigEntry) -> str:
    return f"unsupported_version_{entry.entry_id}"


async def async_setup_entry(hass: HomeAssistant, entry: TrekConfigEntry) -> bool:
    """Set up TREK from a config entry."""
    client = await async_create_client(hass, entry)
    try:
        account = await client.async_validate()
    except TrekAuthError as err:
        await client.async_close()
        raise ConfigEntryAuthFailed(
            translation_domain=DOMAIN, translation_key="auth_failed"
        ) from err
    except TrekUnsupportedVersionError as err:
        # Retrying cannot help until TREK is upgraded, so fail permanently and
        # explain the fix in a repair issue.
        await client.async_close()
        placeholders = {
            "title": entry.title,
            "version": str(err) or "unknown",
            "min_version": MIN_TREK_VERSION,
        }
        ir.async_create_issue(
            hass,
            DOMAIN,
            _issue_id(entry),
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="unsupported_version",
            translation_placeholders=placeholders,
        )
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="unsupported_version",
            translation_placeholders=placeholders,
        ) from err
    except (TrekConnectionError, TrekRateLimitError) as err:
        await client.async_close()
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="cannot_connect"
        ) from err
    except TrekError as err:
        await client.async_close()
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="update_failed",
            translation_placeholders={"error": type(err).__name__},
        ) from err
    ir.async_delete_issue(hass, DOMAIN, _issue_id(entry))

    coordinator = TrekCoordinator(hass, entry, client)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await client.async_close()
        raise
    coordinator.async_schedule_midnight_refresh()

    entry.runtime_data = TrekRuntimeData(
        client=client, coordinator=coordinator, account=account
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TrekConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.client.async_close()
        ir.async_delete_issue(hass, DOMAIN, missing_scopes_issue_id(entry.entry_id))
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: TrekConfigEntry) -> None:
    """Clean up repair issues of a removed entry."""
    ir.async_delete_issue(hass, DOMAIN, _issue_id(entry))
    ir.async_delete_issue(hass, DOMAIN, missing_scopes_issue_id(entry.entry_id))
