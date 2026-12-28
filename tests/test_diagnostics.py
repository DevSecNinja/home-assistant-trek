"""Tests for TREK diagnostics."""

from __future__ import annotations

import json

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.trek.api import AuthKind

from .common import API_KEY, CURRENT, FakeTrekClient, token_data


async def test_api_key_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    init_integration: MockConfigEntry,
) -> None:
    """The API key and title are redacted and a summary of the data is included."""
    hass.config_entries.async_update_entry(init_integration, title="me@example.org")
    result = await get_diagnostics_for_config_entry(hass, hass_client, init_integration)
    assert result["entry"]["data"]["api_key"] == "**REDACTED**"
    assert result["entry"]["title"] == "**REDACTED**"
    assert "me@example.org" not in json.dumps(result)
    assert result["client"] == {
        "auth_kind": "api_key",
        "server_version": "5.3.1",
        "supports_extras": False,
        "has_username": True,
    }
    assert result["coordinator"]["last_update_success"] is True
    snapshot = result["snapshot"]
    assert snapshot["status"] == "travelling"
    assert snapshot["current"]["id"] == 6
    assert snapshot["current"]["packing_items"] is None
    assert snapshot["upcoming"]["id"] == 7
    assert snapshot["unread_notifications"] is None
    assert API_KEY not in json.dumps(result)


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_oauth_diagnostics_hide_secrets(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    init_integration: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Tokens, client IDs, e-mail addresses and trip text stay out."""
    result = await get_diagnostics_for_config_entry(hass, hass_client, init_integration)
    dumped = json.dumps(result)
    token = token_data()
    for secret in (
        token["access_token"],
        token["refresh_token"],
        "dcr-client-id",
        "user@example.com",
        "Lisbon Winter Break",
        "City trip",
        "Dinner at Ramiro",
    ):
        assert secret not in dumped
    assert result["entry"]["data"]["token"] == "**REDACTED**"
    assert result["snapshot"]["unread_notifications"] == 2
    assert result["snapshot"]["current"]["packing_items"] is not None


async def test_diagnostics_without_data(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    init_integration: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Missing snapshot and interval are reported as null."""
    coordinator = init_integration.runtime_data.coordinator
    mock_create_client.trips = [CURRENT]
    await coordinator.async_refresh()
    result = await get_diagnostics_for_config_entry(hass, hass_client, init_integration)
    assert result["snapshot"]["upcoming"] is None

    coordinator.data = None  # type: ignore[assignment]
    coordinator.update_interval = None
    result = await get_diagnostics_for_config_entry(hass, hass_client, init_integration)
    assert result["snapshot"] is None
    assert result["coordinator"]["update_interval_seconds"] is None
