"""Tests for scopes the credentials lack: blocking, repair issue and fix flow."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant.components.repairs import repairs_flow_manager
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.trek.api import AuthKind
from custom_components.trek.api.rest import API_KEY_SCOPES
from custom_components.trek.const import DOMAIN, OAUTH_SCOPES
from custom_components.trek.issues import (
    ISSUE_MISSING_SCOPES,
    REAUTH_MISSING,
    REAUTH_REASON,
)
from custom_components.trek.repairs import async_create_fix_flow

from .common import FakeTrekClient

ISSUE_ID = "missing_scopes_01JTREKTESTENTRY0000000000"
# The OAuth scopes minus the ones that feed bookings, statistics and to-dos.
LIMITED = frozenset(OAUTH_SCOPES) - {"reservations:read", "atlas:read", "todos:read"}


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_missing_scopes_block_features(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Features of missing scopes are skipped, not shown as unknown."""
    mock_create_client.granted_scopes = LIMITED
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    snapshot = mock_config_entry.runtime_data.coordinator.data
    assert snapshot.missing_scopes == ("reservations:read", "todos:read", "atlas:read")
    assert snapshot.current is not None
    assert snapshot.current.reservations == ()
    assert snapshot.current.accommodations != ()
    assert snapshot.current.todos is None
    assert snapshot.next_reservation is None
    assert snapshot.stats is None
    assert snapshot.bucket_list is None
    assert snapshot.unavailable_features == ()
    for call in ("async_get_stats", "async_get_bucket_list"):
        assert call not in mock_create_client.calls

    for entity_id in (
        "sensor.trek_sso_user_next_booking",
        "sensor.trek_sso_user_next_booking_start",
        "sensor.trek_sso_user_countries_visited",
        "sensor.trek_sso_user_bucket_list",
        "sensor.trek_sso_user_open_to_dos",
        "todo.trek_sso_user_trip_to_dos",
    ):
        assert hass.states.get(entity_id) is None, entity_id
    for entity_id in (
        "sensor.trek_sso_user_trip_status",
        "sensor.trek_sso_user_packing_progress",
        "todo.trek_sso_user_packing_list",
        "calendar.trek_sso_user_trips",
    ):
        assert hass.states.get(entity_id) is not None, entity_id

    issue = issue_registry.async_get_issue(DOMAIN, ISSUE_ID)
    assert issue is not None
    assert issue.is_fixable
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.translation_key == ISSUE_MISSING_SCOPES
    assert issue.data == {
        "entry_id": mock_config_entry.entry_id,
        "missing": "reservations:read todos:read atlas:read",
    }
    assert issue.translation_placeholders == {
        "title": mock_config_entry.title,
        "scopes": "reservations:read, todos:read, atlas:read",
    }

    mock_create_client.granted_scopes = None
    await mock_config_entry.runtime_data.coordinator.async_refresh()
    assert issue_registry.async_get_issue(DOMAIN, ISSUE_ID) is None


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_scopes_follow_refreshed_token(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Scopes are checked on every update; unchanged scopes keep the issue."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert issue_registry.async_get_issue(DOMAIN, ISSUE_ID) is None

    coordinator = mock_config_entry.runtime_data.coordinator
    mock_create_client.granted_scopes = frozenset(OAUTH_SCOPES) - {"budget:read"}
    await coordinator.async_refresh()
    assert coordinator.data.current is not None
    assert coordinator.data.current.budget is None
    assert coordinator.data.unavailable_features == ()
    created = issue_registry.async_get_issue(DOMAIN, ISSUE_ID)
    assert created is not None

    with patch(
        "custom_components.trek.coordinator.async_sync_missing_scopes_issue"
    ) as sync:
        await coordinator.async_refresh()
    assert not sync.called


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_new_scope_reported_on_existing_entry(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    issue_registry: ir.IssueRegistry,
) -> None:
    """A scope added to OAUTH_SCOPES in a later version shows as missing."""
    mock_create_client.granted_scopes = frozenset(OAUTH_SCOPES)
    with patch(
        "custom_components.trek.const.OAUTH_SCOPES", (*OAUTH_SCOPES, "future:read")
    ):
        mock_config_entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    snapshot = mock_config_entry.runtime_data.coordinator.data
    assert snapshot.missing_scopes == ("future:read",)
    assert snapshot.blocked_features == frozenset()
    issue = issue_registry.async_get_issue(DOMAIN, ISSUE_ID)
    assert issue is not None
    assert issue.translation_placeholders is not None
    assert issue.translation_placeholders["scopes"] == "future:read"


async def test_api_key_missing_scopes(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    issue_registry: ir.IssueRegistry,
) -> None:
    """API keys report their own scope names."""
    mock_create_client.granted_scopes = frozenset(API_KEY_SCOPES) - {"accommodations"}
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    snapshot = mock_config_entry.runtime_data.coordinator.data
    assert snapshot.current is not None
    assert snapshot.current.accommodations == ()
    assert snapshot.current.reservations != ()
    issue = issue_registry.async_get_issue(DOMAIN, ISSUE_ID)
    assert issue is not None
    assert issue.translation_placeholders is not None
    assert issue.translation_placeholders["scopes"] == "accommodations"


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_issue_removed_with_entry(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Unloading or removing the entry deletes its issue."""
    mock_create_client.granted_scopes = LIMITED
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert issue_registry.async_get_issue(DOMAIN, ISSUE_ID) is not None
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED
    assert issue_registry.async_get_issue(DOMAIN, ISSUE_ID) is None

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert issue_registry.async_get_issue(DOMAIN, ISSUE_ID) is not None
    assert await hass.config_entries.async_remove(mock_config_entry.entry_id)
    assert issue_registry.async_get_issue(DOMAIN, ISSUE_ID) is None


@pytest.mark.parametrize(
    "auth_kind", [AuthKind.OAUTH, AuthKind.API_KEY, AuthKind.CLIENT_CREDENTIALS]
)
async def test_fix_flow_starts_reauth(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    auth_kind: AuthKind,
) -> None:
    """The fix explains what to do and starts reauthentication."""
    mock_create_client.granted_scopes = (
        frozenset({"trips", "stats"})
        if auth_kind is AuthKind.API_KEY
        else frozenset({"trips:read"})
    )
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert await async_setup_component(hass, "repairs", {})
    await hass.async_block_till_done()

    manager = repairs_flow_manager(hass)
    assert manager is not None
    result = await manager.async_init(DOMAIN, data={"issue_id": ISSUE_ID})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == auth_kind.value
    placeholders = result["description_placeholders"]
    assert placeholders is not None
    assert placeholders["title"] == mock_config_entry.title

    result = await manager.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert len(flows) == 1
    assert flows[0]["context"]["source"] == SOURCE_REAUTH
    assert flows[0]["step_id"] == f"reauth_scopes_{auth_kind.value}"


async def test_fix_flow_unknown_entry(hass: HomeAssistant) -> None:
    """An issue of a removed entry cannot be fixed."""
    with pytest.raises(ValueError, match="Unknown config entry"):
        await async_create_fix_flow(hass, ISSUE_ID, {"entry_id": "gone"})
    with pytest.raises(ValueError, match="Unknown config entry"):
        await async_create_fix_flow(hass, ISSUE_ID, None)


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_fix_flow_issue_gone(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    issue_registry: ir.IssueRegistry,
) -> None:
    """The form still shows when the issue was resolved meanwhile."""
    mock_config_entry.add_to_hass(hass)
    flow = await async_create_fix_flow(
        hass, ISSUE_ID, {"entry_id": mock_config_entry.entry_id}
    )
    flow.hass = hass
    flow.issue_id = ISSUE_ID
    result = await flow.async_step_init()
    assert result["type"] is FlowResultType.FORM
    assert result["description_placeholders"] is None
    with patch.object(mock_config_entry, "async_start_reauth") as start:
        await flow.async_step_oauth({})
    assert start.call_args.kwargs["data"] == {
        REAUTH_REASON: ISSUE_MISSING_SCOPES,
        REAUTH_MISSING: [],
    }


@pytest.mark.parametrize("auth_kind", [AuthKind.OAUTH])
async def test_diagnostics_list_scopes(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Diagnostics show granted and missing scopes and blocked features."""
    mock_create_client.granted_scopes = LIMITED
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    result = await get_diagnostics_for_config_entry(
        hass, hass_client, mock_config_entry
    )
    snapshot = result["snapshot"]
    assert snapshot["granted_scopes"] == sorted(LIMITED)
    assert snapshot["missing_scopes"] == [
        "reservations:read",
        "todos:read",
        "atlas:read",
    ]
    assert snapshot["blocked_features"] == [
        "bookings",
        "bucket_list",
        "stats",
        "todos",
    ]
