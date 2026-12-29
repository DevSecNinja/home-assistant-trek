"""Tests for the bundled automation blueprints and their installer."""

from __future__ import annotations

import shutil
from collections.abc import Generator
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import probatio as vol
import pytest
import yaml
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint
from homeassistant.const import Platform
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import template
from homeassistant.helpers.typing import ConfigType, TemplateVarsType
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import load_yaml_dict
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockModule,
    async_fire_time_changed,
    mock_integration,
    mock_platform,
)

from custom_components.trek.api import Reservation, Trip, TripDetail
from custom_components.trek.blueprint_installer import (
    BLUEPRINTS_SOURCE,
    async_install_blueprints,
)
from custom_components.trek.calendar import _detail_events
from custom_components.trek.const import DOMAIN

from .common import FakeTrekClient

BLUEPRINTS = sorted(path.name for path in BLUEPRINTS_SOURCE.glob("*.yaml"))
REPO_URL = "https://github.com/DevSecNinja/home-assistant-trek/blob/main/"
CONTRACT_CHANGED = (
    "The automation blueprints, and automations people wrote themselves, match "
    "on this. If the change is intended, update custom_components/trek/blueprints/ "
    "and the README, and mark the PR as breaking (feat!/fix!) with a "
    "BREAKING CHANGE note on what to change, so it ends up in the release notes."
)


@pytest.fixture(autouse=True)
def only_calendar_platform() -> Generator[None]:
    """Load only the calendar platform."""
    with patch("custom_components.trek.PLATFORMS", [Platform.CALENDAR]):
        yield


@pytest.fixture
def config_dir(hass: HomeAssistant, tmp_path: Path) -> Path:
    """Give Home Assistant an empty config directory."""
    hass.config.config_dir = str(tmp_path)
    return tmp_path


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.parametrize("name", BLUEPRINTS)
def test_blueprint_is_valid(name: str) -> None:
    """Every bundled blueprint is a valid automation blueprint."""
    path = BLUEPRINTS_SOURCE / name
    blueprint = Blueprint(
        load_yaml_dict(str(path)),
        expected_domain="automation",
        schema=AUTOMATION_BLUEPRINT_SCHEMA,
    )
    assert blueprint.metadata["source_url"] == (
        f"{REPO_URL}custom_components/trek/blueprints/{name}"
    )


def test_calendar_contract() -> None:
    """The blueprints recognise bookings by the text of the calendar events."""
    trip = Trip(
        id=6,
        title="Lisbon Winter Break",
        description=None,
        start_date=date(2026, 12, 29),
        end_date=date(2027, 1, 2),
        currency="EUR",
        archived=False,
    )
    detail = TripDetail(
        trip=trip,
        reservations=(
            _flight("KL1691 AMS to LIS", datetime(2026, 12, 29, 8, 40)),
            _flight(
                "HV5953 AMS to LIS",
                datetime(2026, 12, 29, 9, 0),
                id=91,
                status="cancelled",
            ),
        ),
    )

    assert [(event.summary, event.description) for event in _detail_events(detail)] == [
        ("KL1691 AMS to LIS", "Type: flight\nStatus: confirmed"),
        ("HV5953 AMS to LIS", "Type: flight\nStatus: cancelled"),
    ], CONTRACT_CHANGED


async def test_install_adds_missing_blueprints(
    hass: HomeAssistant,
    config_dir: Path,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Missing blueprints are added; an edited one is kept."""
    target = config_dir / "blueprints" / "automation" / DOMAIN
    target.mkdir(parents=True)
    edited = target / BLUEPRINTS[0]
    edited.write_text("# my edits\n", encoding="utf-8")
    assert await async_setup_component(hass, "automation", {})

    await _setup(hass, mock_config_entry)

    assert sorted(path.name for path in target.iterdir()) == BLUEPRINTS
    assert edited.read_text(encoding="utf-8") == "# my edits\n"
    for name in BLUEPRINTS[1:]:
        assert (target / name).read_bytes() == (BLUEPRINTS_SOURCE / name).read_bytes()

    # Later runs leave the folder alone.
    with patch("shutil.copyfile") as copyfile:
        async_install_blueprints(hass)
        await hass.async_block_till_done()
    copyfile.assert_not_called()


async def test_install_needs_automation(
    hass: HomeAssistant,
    config_dir: Path,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
) -> None:
    """Without the automation integration nothing is written."""
    await _setup(hass, mock_config_entry)

    assert not (config_dir / "blueprints").exists()


async def test_install_error_is_logged(
    hass: HomeAssistant,
    config_dir: Path,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A write error is logged and doesn't fail the setup."""
    assert await async_setup_component(hass, "automation", {})
    with patch(
        "custom_components.trek.blueprint_installer._install",
        side_effect=PermissionError("read-only"),
    ):
        await _setup(hass, mock_config_entry)

    assert "Could not add the TREK blueprints" in caplog.text
    assert mock_config_entry.runtime_data is not None


async def test_install_failed_copy_is_retried(
    hass: HomeAssistant,
    config_dir: Path,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A copy that fails halfway leaves nothing behind, so the next run retries."""
    target = config_dir / "blueprints" / "automation" / DOMAIN

    copyfile = shutil.copyfile

    def disk_full(source: Path, destination: Path, **kwargs: Any) -> Path:
        if Path(destination).parent != target:  # Home Assistant's own examples
            return copyfile(source, destination, **kwargs)
        Path(destination).write_text("# half a bluepr", encoding="utf-8")
        raise OSError(28, "No space left on device")

    assert await async_setup_component(hass, "automation", {})
    with patch("shutil.copyfile", side_effect=disk_full):
        await _setup(hass, mock_config_entry)

    assert "No space left on device" in caplog.text
    assert list(target.iterdir()) == []

    async_install_blueprints(hass)
    await hass.async_block_till_done()

    assert sorted(path.name for path in target.iterdir()) == BLUEPRINTS


async def test_install_reloads_automations_using_them(
    hass: HomeAssistant,
    config_dir: Path,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    device_registry: dr.DeviceRegistry,
) -> None:
    """An automation that failed to load without its blueprint works once it's back."""
    await _setup(hass, mock_config_entry)
    calendar = er.async_get(hass).async_get_entity_id(
        Platform.CALENDAR, DOMAIN, f"{mock_config_entry.entry_id}_trips"
    )
    phone = MockConfigEntry(domain="mobile_app")
    phone.add_to_hass(hass)
    device = device_registry.async_get_or_create(
        config_entry_id=phone.entry_id, identifiers={("mobile_app", "pixel")}
    )
    _mock_mobile_app(hass)
    config = {
        "automation": [
            {
                "alias": "Unrelated",
                "triggers": {"trigger": "event", "event_type": "unrelated"},
                "actions": [],
            },
            {
                "alias": "Check in",
                "use_blueprint": {
                    "path": f"{DOMAIN}/{BLUEPRINTS[0]}",
                    "input": {"calendar": calendar, "notify_device": device.id},
                },
            },
        ]
    }
    # The reload reads configuration.yaml again.
    (config_dir / "configuration.yaml").write_text(
        yaml.safe_dump(config), encoding="utf-8"
    )
    assert await async_setup_component(hass, "automation", config)
    await hass.async_block_till_done()
    assert hass.states.get("automation.unrelated").state == "on"
    assert hass.states.get("automation.check_in").state == "unavailable"

    async_install_blueprints(hass)
    await hass.async_block_till_done()

    assert hass.states.get("automation.check_in").state == "on"
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "all"}, blocking=True
    )


def _mock_mobile_app(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Stand in for the Companion app's notify device action.

    The real ``mobile_app`` imports half of Home Assistant (camera,
    conversation) whose requirements this test environment lacks; the
    end-to-end suite uses the real one. Like the real action, this renders
    title, message and data with the automation's variables.
    """
    sent: list[dict[str, Any]] = []

    async def async_call_action_from_config(
        hass: HomeAssistant,
        config: ConfigType,
        variables: TemplateVarsType,
        context: Context | None,
    ) -> None:
        sent.append(
            {
                key: template.render_complex(config[key], variables)
                for key in ("title", "message", "data")
                if key in config
            }
        )

    mock_integration(hass, MockModule("mobile_app"))
    mock_platform(
        hass,
        "mobile_app.device_action",
        SimpleNamespace(  # type: ignore[arg-type]
            ACTION_SCHEMA=cv.DEVICE_ACTION_BASE_SCHEMA.extend(
                {
                    vol.Required("type"): "notify",
                    vol.Required("message"): cv.template,
                    vol.Optional("title"): cv.template,
                    vol.Optional("data"): cv.template_complex,
                }
            ),
            async_call_action_from_config=async_call_action_from_config,
        ),
    )
    return sent


def _flight(title: str, start: datetime, **kwargs: object) -> Reservation:
    return Reservation(
        title=title,
        type=str(kwargs.get("type", "flight")),
        status=str(kwargs.get("status", "confirmed")),
        location="LIS -> AMS",
        start=start,
        end=start + timedelta(hours=3),
        id=int(str(kwargs.get("id", 90))),
        trip_id=6,
    )


@pytest.mark.parametrize(
    ("name", "hours", "title", "message"),
    [
        (
            "flight_departure_reminder.yaml",
            3,
            "Flight in 3 hours",
            "HV5953 LIS to AMS departs at 15:00. Time to leave for the airport.",
        ),
        (
            "flight_check_in_reminder.yaml",
            24,
            "Check in for HV5953 LIS to AMS",
            "Online check-in is open. Departure Tue 29 Dec at 12:00. "
            "Check in and change your seat if you like.",
        ),
        (
            "flight_seat_selection_reminder.yaml",
            72,
            "Pick your seat for HV5953 LIS to AMS",
            "Seat selection for status members is open. Departure Thu 31 Dec at 12:00.",
        ),
    ],
)
async def test_flight_reminder_fires(
    hass: HomeAssistant,
    config_dir: Path,
    mock_config_entry: MockConfigEntry,
    mock_create_client: FakeTrekClient,
    device_registry: dr.DeviceRegistry,
    freezer,  # type: ignore[no-untyped-def]
    name: str,
    hours: int,
    title: str,
    message: str,
) -> None:
    """A reminder fires once per flight at its offset; others are skipped."""
    now = dt_util.now()
    trigger_at = now + timedelta(hours=2)
    departure = (trigger_at + timedelta(hours=hours)).replace(tzinfo=None)
    detail = mock_create_client.details[6]
    mock_create_client.details[6] = replace(
        detail,
        reservations=(
            *detail.reservations,
            _flight("HV5953 LIS to AMS", departure, id=90),
            _flight("HV5955 LIS to AMS", departure, id=91, status="cancelled"),
            _flight("Alfa Pendular", departure, id=92, type="train"),
        ),
    )
    phone = MockConfigEntry(domain="mobile_app")
    phone.add_to_hass(hass)
    device = device_registry.async_get_or_create(
        config_entry_id=phone.entry_id, identifiers={("mobile_app", "pixel")}
    )
    sent = _mock_mobile_app(hass)
    target = config_dir / "blueprints" / "automation" / DOMAIN
    target.mkdir(parents=True)
    shutil.copyfile(BLUEPRINTS_SOURCE / name, target / name)
    await _setup(hass, mock_config_entry)
    calendar = er.async_get(hass).async_get_entity_id(
        Platform.CALENDAR, DOMAIN, f"{mock_config_entry.entry_id}_trips"
    )
    link = "https://example.com/check-in"

    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "use_blueprint": {
                    "path": f"{DOMAIN}/{name}",
                    "input": {
                        "calendar": calendar,
                        "notify_device": device.id,
                        "link": link,
                    },
                }
            }
        },
    )
    await hass.async_block_till_done()
    while dt_util.now() < trigger_at + timedelta(minutes=15):
        freezer.tick(timedelta(minutes=5))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    # Before asserting: a calendar trigger left on fails the test on lingering timers.
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "all"}, blocking=True
    )

    assert sent == [
        {
            "title": title,
            "message": message,
            "data": {"url": link, "clickAction": link},
        }
    ]
