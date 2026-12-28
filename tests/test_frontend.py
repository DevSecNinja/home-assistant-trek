"""Tests for serving the bundled Lovelace cards."""

from __future__ import annotations

import hashlib
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.trek.const import DOMAIN
from custom_components.trek.frontend import CARDS_PATH, CARDS_URL

from .common import FakeTrekClient


async def test_cards_served_and_loaded(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Setup serves the bundle and adds it, cache-busted, to every dashboard."""
    hass.config.components.add("frontend")
    mock_config_entry.add_to_hass(hass)
    with patch("custom_components.trek.frontend.add_extra_js_url") as add_url:
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()

    version = (await async_get_integration(hass, DOMAIN)).version
    digest = hashlib.sha256(CARDS_PATH.read_bytes()).hexdigest()[:12]
    url = f"{CARDS_URL}?v={version}-{digest}"
    add_url.assert_called_once_with(hass, url)
    client = await hass_client()
    resp = await client.get(url)
    assert resp.status == 200
    assert await resp.text() == CARDS_PATH.read_text()
    assert "max-age" in resp.headers.get("Cache-Control", "")


async def test_cards_not_added_without_frontend(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """A headless install still sets up; only the dashboard hook is skipped."""
    assert "frontend" not in hass.config.components
    mock_config_entry.add_to_hass(hass)
    with patch("custom_components.trek.frontend.add_extra_js_url") as add_url:
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()
    add_url.assert_not_called()
