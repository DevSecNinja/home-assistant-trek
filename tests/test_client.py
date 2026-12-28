"""Tests for the client factory."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.trek.api import AuthKind
from custom_components.trek.api.mcp_client import TrekMcpClient
from custom_components.trek.api.rest import TrekRestClient
from custom_components.trek.client import async_create_client

from .common import token_data


async def test_api_key_client(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """API key entries use the REST client."""
    client = await async_create_client(hass, mock_config_entry)
    assert isinstance(client, TrekRestClient)
    assert client.auth_kind is AuthKind.API_KEY


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_oauth_client(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """OAuth entries use MCP with the entry's stored token."""
    mock_config_entry.add_to_hass(hass)
    client = await async_create_client(hass, mock_config_entry)
    assert isinstance(client, TrekMcpClient)
    assert client.auth_kind is AuthKind.OAUTH
    assert await client._token_provider() == token_data()["access_token"]


@pytest.mark.parametrize("auth_kind", [AuthKind.CLIENT_CREDENTIALS])
async def test_client_credentials_client(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Machine clients use MCP with a client credentials token source."""
    client = await async_create_client(hass, mock_config_entry)
    assert isinstance(client, TrekMcpClient)
    assert client.auth_kind is AuthKind.CLIENT_CREDENTIALS
    with patch(
        "custom_components.trek.oauth.async_client_credentials_token",
        return_value={"access_token": "trekoa_machine", "expires_in": 3600},
    ) as mock_token:
        assert await client._token_provider() == "trekoa_machine"
    assert mock_token.call_args.args[1:4] == (
        "https://trek.example.com/oauth/token",
        "machine-client-id",
        "trekcs_" + "c" * 48,
    )
