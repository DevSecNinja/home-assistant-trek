"""Binary sensor for the TREK integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .data import TrekConfigEntry, TripStatus
from .entity import TrekEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrekConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the travelling binary sensor."""
    async_add_entities([TrekTravellingBinarySensor(entry)])


class TrekTravellingBinarySensor(TrekEntity, BinarySensorEntity):
    """On while a trip is in progress."""

    _attr_translation_key = "travelling"

    def __init__(self, entry: TrekConfigEntry) -> None:
        """Initialise the binary sensor."""
        super().__init__(entry, "travelling")

    @property
    def is_on(self) -> bool:
        """Return whether the user is travelling today."""
        return self.snapshot.status is TripStatus.TRAVELLING
