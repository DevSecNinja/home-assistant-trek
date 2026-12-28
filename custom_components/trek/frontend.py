"""Serve and register the bundled TREK Lovelace cards."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Final

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http.server import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

CARDS_FILENAME: Final = "trek-cards.js"
CARDS_PATH: Final = Path(__file__).parent / "www" / CARDS_FILENAME
CARDS_URL: Final = f"/{DOMAIN}_static/{CARDS_FILENAME}"


def _bundle_digest() -> str:
    return hashlib.sha256(CARDS_PATH.read_bytes()).hexdigest()[:12]


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Serve the card bundle and load it on every dashboard.

    The URL carries the integration version and a digest of the bundle, so
    browsers fetch a changed bundle (also a rebuild under the same version)
    while still caching it between changes.
    """
    integration = await async_get_integration(hass, DOMAIN)
    digest = await hass.async_add_executor_job(_bundle_digest)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARDS_URL, str(CARDS_PATH), cache_headers=True)]
    )
    # The frontend is a default integration loaded before config entries;
    # without it (a headless install) there is no dashboard to add cards to.
    if "frontend" in hass.config.components:
        add_extra_js_url(hass, f"{CARDS_URL}?v={integration.version}-{digest}")
