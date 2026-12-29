"""End-to-end tests for the flight reminder blueprints in a real Home Assistant.

Needs the seeded stack, like test_e2e.py; run through ``run.sh``. The module
adds its own API key entry and removes it again (test_e2e.py removes every
TREK entry before it starts anyway). It checks that the integration installs
the blueprints, then registers a fake Companion app, books flights departing
in a few minutes in TREK and expects each blueprint's automation to push one
notification to the app's local push channel.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from e2elib import (
    HA_TZ,
    REPO_ROOT,
    TREK_URL,
    Client,
    check,
    ha_today,
    load_state,
    save_state,
)
from hae2e import (
    HA_STORAGE,
    HomeAssistant,
    PushChannel,
    in_ha_config,
    run,
    wait_for,
)

pytestmark = pytest.mark.e2e

SOURCE = REPO_ROOT / "custom_components" / "trek" / "blueprints"
BLUEPRINTS = sorted(path.name for path in SOURCE.glob("*.yaml"))
FLIGHT_BLUEPRINTS = [name for name in BLUEPRINTS if name.startswith("flight_")]
INSTALLED = HA_STORAGE.parent / "blueprints" / "automation" / "trek"
PREFIX = "E2E blueprint"
FLIGHT = f"{PREFIX} TP1351 AMS to LIS"
LINK = "https://example.com/flight-status/TP1351"
# (title, type, status) booked at the same time; only the first may notify.
BOOKINGS = [
    (FLIGHT, "flight", "confirmed"),
    (f"{PREFIX} TP1353 AMS to LIS", "flight", "cancelled"),
    (f"{PREFIX} train to Schiphol", "train", "confirmed"),
]
DEVICE_NAME = "TREK E2E phone"
# Time between creating the automations and their calendar triggers firing.
LEAD = dt.timedelta(seconds=40)


@pytest.fixture(scope="module")
def state() -> dict[str, Any]:
    st = load_state()
    if st.get("seeded_on") != ha_today().isoformat():
        pytest.fail("tests/e2e/.state.json is missing or stale; run seed.py first")
    return st


@pytest.fixture(scope="module")
def ha(state: dict[str, Any]) -> HomeAssistant:
    client = HomeAssistant.connect(state)
    save_state(state)
    for entry in client.entries():
        client.remove_entry(entry["entry_id"])
    return client


@pytest.fixture(scope="module")
def calendar(ha: HomeAssistant, state: dict[str, Any]) -> Iterator[str]:
    """The calendar of a new API key entry, which is removed afterwards."""
    flow_id = ha.start_flow()["flow_id"]
    ha.configure(flow_id, {"url": TREK_URL, "verify_ssl": True})
    ha.configure(flow_id, {"next_step_id": "api_key"})
    created = ha.configure(flow_id, {"api_key": state["api_keys"]["full"]})
    assert created["type"] == "create_entry", created
    entry_id = created["result"]["entry_id"]
    try:
        yield wait_for(
            lambda: calendar_entity(ha, entry_id),
            timeout=90,
            what="the TREK calendar",
        )
    finally:
        ha.remove_entry(entry_id)


def calendar_entity(ha: HomeAssistant, entry_id: str) -> str | None:
    if ha.entry(entry_id)["state"] != "loaded":
        return None
    entity_id = ha.entities(entry_id).get("trips")
    st = ha.state(entity_id) if entity_id else None
    return entity_id if st and st["state"] != "unavailable" else None


def assert_installed(ha: HomeAssistant) -> None:
    """The bundled files are in the config dir and Home Assistant lists them."""
    for name in BLUEPRINTS:
        assert (INSTALLED / name).read_bytes() == (SOURCE / name).read_bytes(), name
    listed = ha.ws({"type": "blueprint/list", "domain": "automation"})
    for name in BLUEPRINTS:
        metadata = listed.get(f"trek/{name}", {}).get("metadata")
        assert metadata, listed.get(f"trek/{name}")
        assert metadata["domain"] == "automation", metadata
        assert metadata["source_url"].endswith(
            f"/custom_components/trek/blueprints/{name}"
        ), metadata
    # Home Assistant only adds its examples to a missing blueprints folder.
    assert "homeassistant/motion_light.yaml" in listed, sorted(listed)


@contextlib.contextmanager
def companion_app(ha: HomeAssistant) -> Iterator[tuple[str, str]]:
    """Register a phone the way the Companion app does; yield device and webhook.

    ``push_websocket_channel`` makes it a local push device, so notifications
    go to its websocket channel instead of the cloud push service.
    """
    app_device_id = uuid.uuid4().hex
    resp = ha.post(
        "/api/mobile_app/registrations",
        json={
            "device_id": app_device_id,
            "app_id": "io.hatrek.e2e",
            "app_name": "TREK E2E",
            "app_version": "1.0",
            "device_name": DEVICE_NAME,
            "manufacturer": "hatrek",
            "model": "e2e",
            "os_name": "Android",
            "os_version": "16",
            "supports_encryption": False,
            "app_data": {"push_websocket_channel": True},
        },
    )
    assert resp.status_code == 201, f"registration: {resp.status_code} {resp.text}"
    webhook_id = resp.json()["webhook_id"]

    def device() -> dict[str, Any] | None:
        return next(
            (
                d
                for d in ha.ws({"type": "config/device_registry/list"})
                if ["mobile_app", app_device_id] in d["identifiers"]
            ),
            None,
        )

    try:
        yield wait_for(device, timeout=30, what="the phone's device")["id"], webhook_id
    finally:
        resp = ha.get(
            "/api/config/config_entries/entry", params={"domain": "mobile_app"}
        )
        for entry in resp.json():
            if entry["title"] == DEVICE_NAME:
                ha.remove_entry(entry["entry_id"])


@contextlib.contextmanager
def trek_bookings(state: dict[str, Any], departure: dt.datetime) -> Iterator[None]:
    """Book ``BOOKINGS`` on the current trip at ``departure``; delete them after."""
    user = Client()
    user.cookies["127.0.0.1"] = {"trek_session": state["sessions"]["sso_user"]}
    base = f"{TREK_URL}/api/trips/{state['trips']['current']}"
    for res in check(user.get(f"{base}/reservations"), 200)["reservations"]:
        if res["title"].startswith(PREFIX):  # left over from an aborted run
            check(user.delete(f"{base}/reservations/{res['id']}"), 200)
    days = check(user.get(f"{base}/days"), 200)["days"]
    day = next(d for d in days if d["date"] == departure.date().isoformat())
    created: list[int] = []
    try:
        for title, kind, status in BOOKINGS:
            resp = user.post(
                f"{base}/reservations",
                json_body={
                    "title": title,
                    "type": kind,
                    "status": status,
                    "day_id": day["id"],
                    # TREK times are wall-clock times in HA's time zone.
                    "reservation_time": f"{day['date']}T{departure:%H:%M}",
                    "location": "AMS -> LIS",
                },
            )
            created.append(check(resp)["reservation"]["id"])
        yield
    finally:
        for res_id in created:
            check(user.delete(f"{base}/reservations/{res_id}"), 200)


@contextlib.contextmanager
def automations(
    ha: HomeAssistant, inputs: dict[str, Any], names: list[str] = FLIGHT_BLUEPRINTS
) -> Iterator[list[str]]:
    """One automation per blueprint, created through the automation editor API.

    The departure reminder gets ``LINK``; the others keep the empty default.
    """
    ids: list[str] = []
    try:
        for name in names:
            automation_id = f"trek_e2e_{name.removesuffix('.yaml')}"
            extra = {"link": LINK} if name == "flight_departure_reminder.yaml" else {}
            resp = ha.post(
                f"/api/config/automation/config/{automation_id}",
                json={
                    "alias": f"E2E {name}",
                    "description": "",
                    "use_blueprint": {
                        "path": f"trek/{name}",
                        "input": {**inputs, **extra},
                    },
                },
            )
            assert resp.ok, f"automation {name}: {resp.status_code} {resp.text}"
            ids.append(automation_id)

        wait_for(lambda: enabled(ha, ids), timeout=30, what="the automations to be on")
        yield ids
    finally:
        for automation_id in ids:
            ha.delete(f"/api/config/automation/config/{automation_id}")


def enabled(ha: HomeAssistant, ids: list[str]) -> bool:
    """Whether the automations with these ids exist and are on."""
    registry = ha.ws({"type": "config/entity_registry/list"})
    entity_ids = [
        e["entity_id"]
        for e in registry
        if e["platform"] == "automation" and e["unique_id"] in ids
    ]
    return len(entity_ids) == len(ids) and all(
        (ha.state(eid) or {}).get("state") == "on" for eid in entity_ids
    )


def offset_before(seconds: int) -> str:
    """A blueprint offset ("-HH:MM:SS") for ``seconds`` before departure."""
    return f"-{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def runs(ha: HomeAssistant, automation_id: str) -> list[str] | None:
    """How each run of an automation ended, once all bookings triggered it."""
    traces = ha.ws(
        {"type": "trace/list", "domain": "automation", "item_id": automation_id}
    )
    done = sorted(t.get("script_execution") or "" for t in traces)
    return done if len(done) == len(BOOKINGS) else None


def test_blueprints_installed(ha: HomeAssistant, calendar: str) -> None:
    """Installed with the integration, and a deleted one is back after a restart.

    An automation using the deleted blueprint fails to load at startup and
    works again once the blueprint is back.
    """
    assert len(FLIGHT_BLUEPRINTS) == 3, BLUEPRINTS
    wait_for(
        lambda: all((INSTALLED / name).exists() for name in BLUEPRINTS),
        timeout=30,
        what=f"the blueprints in {INSTALLED}",
    )
    assert_installed(ha)

    deleted = BLUEPRINTS[0]
    with (
        companion_app(ha) as (device_id, _),
        automations(
            ha, {"calendar": calendar, "notify_device": device_id}, [deleted]
        ) as ids,
    ):
        # The config dir may be root-owned; delete as root, as run.sh does.
        in_ha_config("rm", f"/config/blueprints/automation/trek/{deleted}")
        assert not (INSTALLED / deleted).exists()
        run("docker", "compose", "restart", "homeassistant")
        ha.wait_running()
        wait_for(
            lambda: (INSTALLED / deleted).exists(),
            timeout=30,
            what=f"{deleted} to be installed again at startup",
        )
        wait_for(
            lambda: enabled(ha, ids),
            timeout=30,
            what=f"the automation using {deleted} to be on again",
        )
    assert_installed(ha)


def test_flight_reminders_notify_phone(
    ha: HomeAssistant, state: dict[str, Any], calendar: str
) -> None:
    """Each blueprint pushes one notification for a confirmed flight only.

    A cancelled flight and a train leave at the same time and must be skipped.
    """
    now = dt.datetime.now(HA_TZ)
    departure = (now + dt.timedelta(minutes=4)).replace(second=0, microsecond=0)
    with (
        trek_bookings(state, departure),
        companion_app(ha) as (device_id, webhook_id),
        PushChannel(ha, webhook_id) as channel,
    ):
        # The calendar trigger reads the calendar entity, which serves the
        # last TREK refresh.
        ha.request_update([calendar])
        span = (
            (departure - dt.timedelta(hours=1)).isoformat(),
            (departure + dt.timedelta(hours=2)).isoformat(),
        )

        def booked() -> dict[str, str] | None:
            events = {
                e["summary"]: e.get("description") or ""
                for e in ha.calendar_events(calendar, *span)
                if e["summary"].startswith(PREFIX)
            }
            return events if len(events) == len(BOOKINGS) else None

        events = wait_for(booked, timeout=60, interval=2, what="the new bookings")
        for title, kind, status in BOOKINGS:
            assert events[title] == f"Type: {kind}\nStatus: {status}", events

        before = int((departure - dt.datetime.now(HA_TZ) - LEAD).total_seconds())
        assert before > 0, "the bookings took too long to show up"
        fire_at = departure - dt.timedelta(seconds=before)
        inputs = {
            "calendar": calendar,
            "notify_device": device_id,
            "offset": offset_before(before),
        }
        with automations(ha, inputs) as ids:
            wait = (fire_at - dt.datetime.now(HA_TZ)).total_seconds() + 30
            received: dict[str, dict[str, Any]] = {}
            for _ in FLIGHT_BLUEPRINTS:
                notification = channel.next(timeout=max(wait, 5))
                assert notification is not None, f"got only {sorted(received)}"
                arrived = dt.datetime.now(HA_TZ)
                assert fire_at - dt.timedelta(seconds=2) <= arrived, (fire_at, arrived)
                assert notification["title"] not in received, notification
                received[notification["title"]] = notification
            assert channel.next(timeout=10) is None, "only the confirmed flight counts"

            when = f"{departure:%a} {departure.day} {departure:%b} at {departure:%H:%M}"
            assert received == {
                "Flight in 0 hours": {
                    "title": "Flight in 0 hours",
                    "message": f"{FLIGHT} departs at {departure:%H:%M}."
                    " Time to leave for the airport.",
                    "data": {"url": LINK, "clickAction": LINK},
                },
                f"Check in for {FLIGHT}": {
                    "title": f"Check in for {FLIGHT}",
                    "message": f"Online check-in is open. Departure {when}."
                    " Check in and change your seat if you like.",
                    "data": {},
                },
                f"Pick your seat for {FLIGHT}": {
                    "title": f"Pick your seat for {FLIGHT}",
                    "message": "Seat selection for status members is open."
                    f" Departure {when}.",
                    "data": {},
                },
            }

            # All three bookings triggered each automation; the condition
            # stopped the cancelled flight and the train.
            for automation_id in ids:
                assert wait_for(
                    lambda item_id=automation_id: runs(ha, item_id),
                    timeout=15,
                    what=f"the traces of {automation_id}",
                ) == ["failed_conditions", "failed_conditions", "finished"]
