"""Tests for setting up and unloading TREK."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.trek.api import (
    TrekAuthError,
    TrekConnectionError,
    TrekRateLimitError,
    TrekResponseError,
    TrekUnsupportedVersionError,
)
from custom_components.trek.const import DOMAIN, MIN_TREK_VERSION

from .common import FakeTrekClient


async def test_setup_and_unload(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """The entry loads, exposes runtime data and closes the client on unload."""
    assert init_integration.state is ConfigEntryState.LOADED
    runtime = init_integration.runtime_data
    assert runtime.client is mock_create_client
    assert runtime.account.unique_id == "2"
    assert runtime.coordinator.data is not None
    assert hass.states.async_all()

    assert await hass.config_entries.async_unload(init_integration.entry_id)
    assert init_integration.state is ConfigEntryState.NOT_LOADED
    assert mock_create_client.closed


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (TrekConnectionError("down"), "cannot_connect"),
        (TrekRateLimitError("slow"), "cannot_connect"),
        (TrekResponseError("odd"), "update_failed"),
    ],
)
async def test_setup_not_ready(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    error: Exception,
    key: str,
) -> None:
    """Temporary failures retry setup and close the client."""
    mock_create_client.errors["async_validate"] = error
    mock_config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert mock_config_entry.error_reason_translation_key == key
    assert mock_create_client.closed


async def test_setup_auth_failed(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Rejected credentials start reauthentication."""
    mock_create_client.errors["async_validate"] = TrekAuthError("nope")
    mock_config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    assert mock_create_client.closed
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_unsupported_version_issue(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    issue_registry: ir.IssueRegistry,
) -> None:
    """An old TREK fails setup permanently with a repair issue.

    The issue clears once TREK is upgraded and the entry is reloaded.
    """
    issue_id = f"unsupported_version_{mock_config_entry.entry_id}"
    mock_create_client.errors["async_validate"] = TrekUnsupportedVersionError("5.2.0")
    mock_config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    assert mock_config_entry.error_reason_translation_key == "unsupported_version"
    assert mock_create_client.closed
    issue = issue_registry.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "unsupported_version"
    assert issue.translation_placeholders == {
        "title": mock_config_entry.title,
        "version": "5.2.0",
        "min_version": MIN_TREK_VERSION,
    }

    mock_create_client.errors.clear()
    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert issue_registry.async_get_issue(DOMAIN, issue_id) is None

    mock_create_client.errors["async_validate"] = TrekUnsupportedVersionError("")
    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    issue = issue_registry.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_placeholders["version"] == "unknown"
    assert await hass.config_entries.async_remove(mock_config_entry.entry_id)
    assert issue_registry.async_get_issue(DOMAIN, issue_id) is None


async def test_first_refresh_failure_closes_client(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """A failing first refresh retries setup and closes the client."""
    mock_create_client.errors["async_get_trips"] = TrekConnectionError("down")
    mock_config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert mock_create_client.closed


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_unload_failure_keeps_client(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """The client stays open when a platform fails to unload."""
    with patch(
        "homeassistant.config_entries.ConfigEntries.async_unload_platforms",
        return_value=False,
    ):
        assert not await hass.config_entries.async_unload(init_integration.entry_id)
    assert not mock_create_client.closed
