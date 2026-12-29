"""Base entity for the TREK integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import CONF_URL
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from yarl import URL

from .const import DOMAIN
from .coordinator import TrekCoordinator

if TYPE_CHECKING:
    from .data import TrekConfigEntry, TrekSnapshot


def device_name(entry: TrekConfigEntry) -> str:
    """Return the name of the entry's device: ``TREK <username or host>``."""
    url: str = entry.data[CONF_URL]
    name = entry.runtime_data.account.username or URL(url).host or url
    return f"TREK {name}"


class TrekEntity(CoordinatorEntity[TrekCoordinator]):
    """An entity of the single TREK service device of a config entry."""

    _attr_has_entity_name = True

    def __init__(self, entry: TrekConfigEntry, key: str) -> None:
        """Bind the entity to the entry's coordinator and device."""
        super().__init__(entry.runtime_data.coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=device_name(entry),
            manufacturer="TREK",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=entry.data[CONF_URL],
        )

    @property
    def snapshot(self) -> TrekSnapshot:
        """Return the latest coordinator data."""
        return self.coordinator.data
