"""Tests for the TREK binary sensor."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.trek.api import TrekConnectionError
from custom_components.trek.const import DOMAIN

from .common import PAST, UPCOMING, FakeTrekClient


@pytest.fixture(autouse=True)
def only_binary_sensor_platform() -> Generator[None]:
    """Load only the binary sensor platform."""
    with patch("custom_components.trek.PLATFORMS", [Platform.BINARY_SENSOR]):
        yield


def _state(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        Platform.BINARY_SENSOR, DOMAIN, f"{entry.entry_id}_travelling"
    )
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state is not None
    return state.state


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_snapshot(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """The travelling sensor matches the snapshot."""
    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


async def test_travelling_transitions(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """On only while a trip is in progress; unavailable when refresh fails."""
    assert _state(hass, init_integration) == STATE_ON

    fake_client.trips = [PAST, UPCOMING]
    await _refresh(hass, init_integration)
    assert _state(hass, init_integration) == STATE_OFF

    fake_client.trips = [PAST]
    await _refresh(hass, init_integration)
    assert _state(hass, init_integration) == STATE_OFF

    fake_client.errors["async_get_trips"] = TrekConnectionError("down")
    await _refresh(hass, init_integration)
    assert _state(hass, init_integration) == STATE_UNAVAILABLE
