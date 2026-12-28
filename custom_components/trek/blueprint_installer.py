"""Install the bundled automation blueprints."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.start import async_at_started

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

BLUEPRINTS_SOURCE: Final = Path(__file__).parent / "blueprints"


def _install(target: Path) -> list[str]:
    """Copy the bundled blueprints that are missing from ``target``."""
    installed: list[str] = []
    for source in sorted(BLUEPRINTS_SOURCE.glob("*.yaml")):
        destination = target / source.name
        if destination.exists():
            continue
        target.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        installed.append(source.name)
    return installed


@callback
def async_install_blueprints(hass: HomeAssistant) -> None:
    """Add the bundled blueprints to ``blueprints/automation/trek``.

    A blueprint that already exists there is left alone, so edits survive
    updates; deleting one brings the bundled version back on the next start.
    This runs once Home Assistant has started: the automation integration only
    copies its own example blueprints into a missing ``blueprints/automation``,
    and creating that folder first would skip them.
    """

    async def _async_install(hass: HomeAssistant) -> None:
        if "automation" not in hass.config.components:
            return
        target = Path(hass.config.path("blueprints", "automation", DOMAIN))
        try:
            installed = await hass.async_add_executor_job(_install, target)
        except OSError as err:
            _LOGGER.warning("Could not add the TREK blueprints to %s: %s", target, err)
            return
        if installed:
            _LOGGER.info(
                "Added the TREK blueprints %s to %s", ", ".join(installed), target
            )

    async_at_started(hass, _async_install)
