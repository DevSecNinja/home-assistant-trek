"""Shared fixtures for the offline test suite."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Generator
from unittest.mock import PropertyMock, patch

import pytest
from homeassistant.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.syrupy import HomeAssistantSnapshotExtension
from syrupy.assertion import SnapshotAssertion

from custom_components.trek.api import AuthKind
from custom_components.trek.const import (
    CONF_AUTH_KIND,
    CONF_OAUTH_CLIENT_ID,
    CONF_OAUTH_CLIENT_SECRET,
    DOMAIN,
)

from .common import API_KEY, NOW, TIME_ZONE, URL, FakeTrekClient, token_data


@pytest.fixture(autouse=True, scope="session")
def mock_bluetooth_adapters() -> Generator[None]:
    """Replace the plugin's Bluetooth adapter mocks with a no-op.

    The plugin patches ``habluetooth.util.recover_adapter``, which the pinned
    habluetooth no longer has, so the original fixture errors on every test.
    TREK does not use Bluetooth.
    """
    yield


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    enable_custom_integrations: None,
) -> Generator[None]:
    """Enable loading custom_components in every test."""
    return


@pytest.fixture(autouse=True)
async def set_time_zone_and_now(hass: HomeAssistant, freezer) -> None:  # type: ignore[no-untyped-def]
    """Run every test at ``NOW`` in the seed's time zone."""
    freezer.move_to(NOW)
    await hass.config.async_set_time_zone(TIME_ZONE)


@pytest.fixture
def entity_registry_enabled_by_default() -> Generator[None]:
    """Create entities that are disabled by default as enabled."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        return_value=True,
        new_callable=PropertyMock,
    ):
        yield


@pytest.fixture
def snapshot(snapshot: SnapshotAssertion) -> SnapshotAssertion:
    """Use the Home Assistant serializer for stable registry and state output."""
    return snapshot.use_extension(HomeAssistantSnapshotExtension)


@pytest.fixture
def auth_kind() -> AuthKind:
    """Credential type of the entry under test; override per module/test."""
    return AuthKind.API_KEY


@pytest.fixture
def mock_config_entry(auth_kind: AuthKind) -> MockConfigEntry:
    """A config entry for the selected credential type."""
    data: dict[str, object] = {
        CONF_URL: URL,
        CONF_VERIFY_SSL: True,
        CONF_AUTH_KIND: auth_kind.value,
    }
    unique_id: str | None = None
    if auth_kind is AuthKind.API_KEY:
        data[CONF_API_KEY] = API_KEY
    elif auth_kind is AuthKind.OAUTH:
        data |= {
            "auth_implementation": f"{DOMAIN}_dcr-client-id",
            CONF_OAUTH_CLIENT_ID: "dcr-client-id",
            "token": token_data(),
        }
        unique_id = f"{URL}#2"
    else:
        data |= {
            CONF_OAUTH_CLIENT_ID: "machine-client-id",
            CONF_OAUTH_CLIENT_SECRET: "trekcs_" + "c" * 48,
        }
        unique_id = f"{URL}#2"
    return MockConfigEntry(
        domain=DOMAIN,
        title="TREK (trek.example.com)",
        data=data,
        unique_id=unique_id,
        version=1,
        entry_id="01JTREKTESTENTRY0000000000",
    )


@pytest.fixture
def fake_client(auth_kind: AuthKind) -> FakeTrekClient:
    """The client the integration will use."""
    return FakeTrekClient(auth_kind)


@pytest.fixture
def mock_create_client(fake_client: FakeTrekClient) -> Generator[FakeTrekClient]:
    """Make the integration use ``fake_client`` instead of a real transport."""
    with patch("custom_components.trek.async_create_client", return_value=fake_client):
        yield fake_client


@pytest.fixture
async def init_integration(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> AsyncGenerator[MockConfigEntry]:
    """Set up the integration with the fake client."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    yield mock_config_entry
