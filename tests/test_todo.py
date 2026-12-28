"""Tests for the TREK to-do lists."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import replace
from datetime import date
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.components.todo.const import DOMAIN as TODO_DOMAIN
from homeassistant.const import (
    ATTR_SUPPORTED_FEATURES,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.trek.api import AuthKind, ChecklistItem, TrekConnectionError
from custom_components.trek.const import DOMAIN

from .common import PAST, UPCOMING, FakeTrekClient


@pytest.fixture
def auth_kind() -> AuthKind:
    """Checklists need OAuth."""
    return AuthKind.OAUTH


@pytest.fixture(autouse=True)
def only_todo_platform() -> Generator[None]:
    """Load only the to-do platform."""
    with patch("custom_components.trek.PLATFORMS", [Platform.TODO]):
        yield


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(
        Platform.TODO, DOMAIN, f"{entry.entry_id}_{key}"
    )


async def _get_items(hass: HomeAssistant, entity_id: str) -> list[dict[str, Any]]:
    response = await hass.services.async_call(
        TODO_DOMAIN,
        "get_items",
        {"entity_id": entity_id},
        blocking=True,
        return_response=True,
    )
    assert response is not None
    items: list[dict[str, Any]] = response[entity_id]["items"]  # type: ignore[index,assignment]
    return items


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_snapshot(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Both lists match the snapshot."""
    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


async def test_items(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """Items map to read-only to-do items of the focus trip."""
    packing_id = _entity_id(hass, init_integration, "packing")
    todos_id = _entity_id(hass, init_integration, "todos")
    assert packing_id is not None
    assert todos_id is not None

    state = hass.states.get(packing_id)
    assert state is not None
    assert state.state == "1"
    assert ATTR_SUPPORTED_FEATURES not in state.attributes
    assert await _get_items(hass, packing_id) == [
        {"summary": "Passport", "uid": "1", "status": "completed"},
        {"summary": "Charger", "uid": "2", "status": "completed"},
        {"summary": "Umbrella", "uid": "3", "status": "needs_action"},
    ]

    detail = fake_client.details[6]
    fake_client.details[6] = replace(
        detail,
        todos=(
            ChecklistItem(
                id=5,
                name="Book museum",
                checked=False,
                due_date=date(2026, 12, 29),
                description="Gulbenkian",
            ),
        ),
    )
    await _refresh(hass, init_integration)
    assert await _get_items(hass, todos_id) == [
        {
            "summary": "Book museum",
            "uid": "5",
            "status": "needs_action",
            "due": "2026-12-29",
            "description": "Gulbenkian",
        }
    ]

    # The upcoming trip has empty lists.
    fake_client.trips = [PAST, UPCOMING]
    await _refresh(hass, init_integration)
    state = hass.states.get(packing_id)
    assert state is not None
    assert state.state == "0"
    assert await _get_items(hass, packing_id) == []

    # Without any trip the lists stay available but unknown.
    fake_client.trips = [PAST]
    await _refresh(hass, init_integration)
    state = hass.states.get(todos_id)
    assert state is not None
    assert state.state == STATE_UNKNOWN
    assert await _get_items(hass, todos_id) == []

    fake_client.errors["async_get_trips"] = TrekConnectionError("down")
    await _refresh(hass, init_integration)
    state = hass.states.get(todos_id)
    assert state is not None
    assert state.state == STATE_UNAVAILABLE


async def test_list_dropped_later_reports_unknown(
    hass: HomeAssistant, fake_client: FakeTrekClient, init_integration: MockConfigEntry
) -> None:
    """A list that TREK stops providing turns unknown."""
    fake_client.details[6] = replace(fake_client.details[6], packing=None)
    await _refresh(hass, init_integration)
    packing_id = _entity_id(hass, init_integration, "packing")
    assert packing_id is not None
    state = hass.states.get(packing_id)
    assert state is not None
    assert state.state == STATE_UNKNOWN


async def test_disabled_list_not_created(
    hass: HomeAssistant,
    fake_client: FakeTrekClient,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """A checklist TREK does not provide at setup is not created."""
    fake_client.details[6] = replace(fake_client.details[6], packing=None)
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert _entity_id(hass, mock_config_entry, "packing") is None
    assert _entity_id(hass, mock_config_entry, "todos") is not None


@pytest.mark.parametrize("auth_kind", [AuthKind.API_KEY])
async def test_not_created_with_api_key(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """API keys cannot read checklists, so no lists are created."""
    assert _entity_id(hass, init_integration, "packing") is None
    assert _entity_id(hass, init_integration, "todos") is None
