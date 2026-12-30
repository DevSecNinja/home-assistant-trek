"""End-to-end tests: the integration in a real Home Assistant against TREK.

Needs the stack from compose.yaml, seeded by seed.py; run through ``run.sh``
(or ``mise run e2e``). Everything goes through HA's public REST and websocket
API, the way the frontend would, and TREK is driven as the user's browser.

The tests share state and run in file order: API key entry, client
credentials entry, OAuth entry, a second user's client credentials entry,
an unticked scope on the consent page, revocation and reauth, token rotation
across HA restarts (SC-006), TREK outage recovery (SC-005), diagnostics.
"""

from __future__ import annotations

import datetime as dt
import re
import time
import urllib.parse
from typing import Any

import pytest
import seed
from e2elib import (
    HA_TZ,
    HERE,
    OIDC_CLIENT_SECRET,
    POCKET_ID_STATIC_API_KEY,
    TREK_ADMIN_PASSWORD,
    TREK_URL,
    Client,
    check,
    ha_today,
    load_state,
    save_state,
    trek_sso_login,
)
from hae2e import (
    FRONTEND_HEADERS,
    HA_OWNER,
    TREK_CONTAINER,
    HomeAssistant,
    approve_consent,
    expire_stored_token,
    follow_ha_callback,
    machine_token,
    mcp_tool,
    run,
    secrets_in,
    stored_entry,
    wait_for,
    write_artifact,
)

pytestmark = pytest.mark.e2e

TZ = HA_TZ
# The TREK image tag in compose.yaml, which Renovate bumps.
_TREK_IMAGE = re.search(
    r"image: (?:docker\.io/)?mauriceboe/trek:v?([^@\s]+)",
    (HERE / "compose.yaml").read_text(encoding="utf-8"),
)
assert _TREK_IMAGE, "no TREK image in compose.yaml"
TREK_VERSION = _TREK_IMAGE.group(1)
CORE_KEYS = {
    "trip_status",
    "current_trip",
    "current_trip_day",
    "next_trip",
    "days_until_next_trip",
    "last_trip",
    "days_since_last_trip",
    "trip_departure",
    "trip_return",
    "next_reservation",
    "next_reservation_start",
    "total_trips",
    "countries_visited",
    "days_travelled",
    "distance_travelled",
    "bucket_list",
    "travelling",
    "trips",
}
EXTRA_KEYS = {
    "trip_budget",
    "packing_progress",
    "open_todos",
    "packing",
    "todos",
}
# Registered but disabled by default; test_oauth_entry enables them on the
# OAuth entry, so its later checks cover them too.
DISABLED_CORE_KEYS = {"cities_visited", "places_visited"}
DISABLED_EXTRA_KEYS = {"unread_notifications"}
DISABLED_KEYS = DISABLED_CORE_KEYS | DISABLED_EXTRA_KEYS
OAUTH_KEYS = CORE_KEYS | EXTRA_KEYS | DISABLED_KEYS
STATS_KEYS = {
    "total_trips": "total_trips",
    "countries_visited": "total_countries",
    "cities_visited": "total_cities",
    "places_visited": "total_places",
    "days_travelled": "total_days",
    "distance_travelled": "total_distance_km",
}


# --- fixtures


@pytest.fixture(scope="module")
def state() -> dict[str, Any]:
    st = load_state()
    if not st.get("trips"):
        pytest.fail("tests/e2e/.state.json has no seeded trips; run seed.py first")
    if st.get("seeded_on") != ha_today().isoformat():
        pytest.fail(
            f"seed is from {st.get('seeded_on')}; run seed.py again"
            " (trip dates are relative to today)"
        )
    return st


@pytest.fixture(scope="module")
def ha(state: dict[str, Any]) -> HomeAssistant:
    client = HomeAssistant.connect(state)
    save_state(state)
    for flow in client.flows_in_progress():
        client.abort_flow(flow["flow_id"])
    for entry in client.entries():
        client.remove_entry(entry["entry_id"])
    return client


@pytest.fixture(scope="module")
def specs(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    today = dt.date.fromisoformat(state["seeded_on"])
    return {s["key"]: s for s in seed.trip_specs(today)}


@pytest.fixture(scope="module")
def browser() -> Client:
    """The SSO user's browser; logs in to TREK through Pocket ID on demand."""
    return Client()


@pytest.fixture(scope="module")
def shared() -> dict[str, Any]:
    """Entry ids and diagnostics handed from one test to the next."""
    return {"diagnostics": {}}


@pytest.fixture(scope="module")
def trek_v1(state: dict[str, Any]) -> dict[str, Any]:
    """Ground truth from TREK's REST API, read with the seeded key."""
    headers = {"Authorization": f"Bearer {state['api_keys']['full']}"}
    get = Client(default_headers=headers).get
    return {
        "stats": check(get(f"{TREK_URL}/api/v1/stats"), 200),
        "bucket_list": check(get(f"{TREK_URL}/api/v1/bucket-list"), 200)["items"],
    }


# --- helpers


def sso_login(browser: Client) -> None:
    trek_sso_login(browser)


def run_user_step(ha: HomeAssistant) -> dict[str, Any]:
    form = ha.start_flow()
    assert form["type"] == "form" and form["step_id"] == "user", form
    menu = ha.configure(form["flow_id"], {"url": TREK_URL, "verify_ssl": True})
    assert menu["type"] == "menu" and menu["step_id"] == "auth_method", menu
    assert set(menu["menu_options"]) >= {"api_key", "oauth", "client_credentials"}, menu
    return menu


def wait_loaded(ha: HomeAssistant, entry_id: str, keys: set[str]) -> dict[str, str]:
    def ready() -> dict[str, str] | None:
        if ha.entry(entry_id)["state"] != "loaded":
            return None
        entities = ha.entities(entry_id)
        if not keys <= set(entities):
            return None
        status = ha.state(entities["trip_status"])
        return (
            entities
            if status and status["state"] not in ("unavailable", "unknown")
            else None
        )

    return wait_for(
        ready, timeout=90, what=f"entry {entry_id} loaded with {sorted(keys)}"
    )


def assert_disabled_by_default(
    ha: HomeAssistant, entry_id: str, keys: set[str]
) -> dict[str, dict[str, Any]]:
    """The rarely used sensors are registered, disabled and without a state."""
    registry = ha.registry(entry_id)
    for key in keys:
        assert registry[key]["disabled_by"] == "integration", registry[key]
        assert ha.state(registry[key]["entity_id"]) is None, key
    return registry


def enable_disabled_by_default(
    ha: HomeAssistant, entry_id: str, keys: set[str]
) -> dict[str, str]:
    """Enable the sensors that start disabled and wait for the entry reload."""
    registry = assert_disabled_by_default(ha, entry_id, keys)
    result = ha.enable_entities([registry[key]["entity_id"] for key in sorted(keys)])
    assert result.get("reload_delay"), result

    def reloaded() -> dict[str, str] | None:
        if ha.entry(entry_id)["state"] != "loaded":
            return None
        entities = ha.entities(entry_id)
        states = [ha.state(eid) for eid in entities.values()]
        if not all(live(s) and s["state"] != "unavailable" for s in states):
            return None
        return entities

    return wait_for(
        reloaded, timeout=120, what=f"entry {entry_id} reloaded with {sorted(keys)}"
    )


def local(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value).astimezone(TZ)


def at(day: dt.date, hhmm: str) -> dt.datetime:
    return dt.datetime.combine(day, dt.time.fromisoformat(hhmm), TZ)


def day_of(spec: dict[str, Any], idx: int) -> dt.date:
    days = (spec["end"] - spec["start"]).days + 1
    return spec["start"] + dt.timedelta(days=idx if idx >= 0 else days + idx)


def timed_bookings(spec: dict[str, Any]) -> list[tuple[str, dt.datetime, dt.datetime]]:
    """(title, start, end) for every seeded booking with a time."""
    out = []
    for fl in spec["flights"]:
        start = at(day_of(spec, fl["day"]), fl["time"])
        out.append(
            (
                fl["title"],
                start,
                at(day_of(spec, fl.get("end_day", fl["day"])), fl["end"]),
            )
        )
    for res in spec["extra_reservations"]:
        if res["day"] is not None:
            start = at(day_of(spec, res["day"]), res["time"])
            out.append((res["title"], start, start + dt.timedelta(hours=1)))
    return out


def assert_core_entities(
    ha: HomeAssistant,
    entities: dict[str, str],
    state: dict[str, Any],
    specs: dict[str, dict[str, Any]],
    trek_v1: dict[str, Any],
) -> None:
    today = ha_today()
    current, upcoming, past = specs["current"], specs["upcoming"], specs["past"]
    s = {key: ha.state(eid) for key, eid in entities.items()}

    assert s["trip_status"]["state"] == "travelling"
    assert s["travelling"]["state"] == "on"

    cur = s["current_trip"]
    assert cur["state"] == current["title"]
    assert str(cur["attributes"]["trip_id"]) == str(state["trips"]["current"])
    assert str(cur["attributes"]["start_date"]) == current["start"].isoformat()
    assert str(cur["attributes"]["end_date"]) == current["end"].isoformat()
    assert cur["attributes"]["currency"] == current["currency"]

    day = s["current_trip_day"]
    assert int(day["state"]) == (today - current["start"]).days + 1
    assert (
        int(day["attributes"]["days_total"])
        == (current["end"] - current["start"]).days + 1
    )

    nxt = s["next_trip"]
    assert nxt["state"] == upcoming["title"]
    assert str(nxt["attributes"]["trip_id"]) == str(state["trips"]["upcoming"])
    assert float(s["days_until_next_trip"]["state"]) == (upcoming["start"] - today).days

    last = s["last_trip"]
    assert last["state"] == past["title"]
    assert str(last["attributes"]["end_date"]) == past["end"].isoformat()
    assert float(s["days_since_last_trip"]["state"]) == (today - past["end"]).days
    # TREK's last trip is the Lisbon trip under way, not Rome, so its countries
    # must not be shown for Rome (and MCP never has them).
    assert trek_v1["stats"]["last_trip"]["title"] == current["title"]
    assert "countries" not in last["attributes"], last["attributes"]

    assert local(s["trip_departure"]["state"]).date() == current["start"]
    assert local(s["trip_return"]["state"]).date() == current["end"]

    now = dt.datetime.now(TZ)
    coming = sorted(
        (
            b
            for key in ("current", "upcoming")
            for b in timed_bookings(specs[key])
            if b[1] > now
        ),
        key=lambda b: b[1],
    )
    assert s["next_reservation"]["state"] == coming[0][0]
    assert local(s["next_reservation_start"]["state"]) == coming[0][1]

    stats = trek_v1["stats"]
    assert set(STATS_KEYS) - set(s) <= DISABLED_CORE_KEYS, sorted(s)
    for key, field in STATS_KEYS.items():
        if key not in s:
            continue
        assert float(s[key]["state"]) == pytest.approx(float(stats[field]), abs=0.05), (
            key
        )
    assert int(s["bucket_list"]["state"]) == len(trek_v1["bucket_list"])
    assert set(s["bucket_list"]["attributes"]["items"]) == {
        i["name"] for i in trek_v1["bucket_list"]
    }


def assert_extra_entities(
    ha: HomeAssistant,
    entities: dict[str, str],
    state: dict[str, Any],
    specs: dict[str, dict[str, Any]],
) -> None:
    """OAuth-only entities: budget, packing, to-dos, notifications, lists."""
    current = specs["current"]
    s = {
        key: ha.state(entities[key])
        for key in EXTRA_KEYS | (DISABLED_EXTRA_KEYS & set(entities))
    }

    machine = state["oauth_machine_client"]
    token = machine_token(
        machine["client_id"], machine["client_secret"], "trips:read budget:read"
    )
    budget = mcp_tool(token, "list_budget_items", {"tripId": state["trips"]["current"]})
    assert float(s["trip_budget"]["state"]) == pytest.approx(
        float(budget["total"]), abs=0.01
    )
    assert s["trip_budget"]["attributes"]["unit_of_measurement"] == current["currency"]

    packed = sum(1 for item in current["packing"] if item[2])
    total = len(current["packing"])
    assert float(s["packing_progress"]["state"]) == round(100 * packed / total)
    assert s["packing_progress"]["attributes"]["packed"] == packed
    assert s["packing_progress"]["attributes"]["total"] == total
    assert int(s["open_todos"]["state"]) == len(current["todos"])

    user = Client()
    user.cookies["127.0.0.1"] = {"trek_session": state["sessions"]["sso_user"]}
    unread = check(user.get(f"{TREK_URL}/api/notifications/in-app/unread-count"), 200)[
        "count"
    ]
    assert unread >= 1
    if "unread_notifications" in s:
        assert int(s["unread_notifications"]["state"]) == unread

    lists = ha.service(
        "todo",
        "get_items",
        {"entity_id": [entities["packing"], entities["todos"]]},
        response=True,
    )["service_response"]
    packing = {i["summary"]: i for i in lists[entities["packing"]]["items"]}
    assert set(packing) == {name for name, *_ in current["packing"]}
    for name, _cat, checked, _qty in current["packing"]:
        assert packing[name]["status"] == (
            "completed" if checked else "needs_action"
        ), name
    todos = {i["summary"]: i for i in lists[entities["todos"]]["items"]}
    assert set(todos) == {name for name, *_ in current["todos"]}
    for name, due_offset, _prio, description in current["todos"]:
        assert todos[name]["status"] == "needs_action"
        assert (
            todos[name]["due"]
            == (current["start"] + dt.timedelta(days=due_offset)).isoformat()
        ), name
        assert todos[name].get("description") == (description or None), name


def assert_calendar(
    ha: HomeAssistant, entity_id: str, specs: dict[str, dict[str, Any]]
) -> None:
    today = ha_today()
    start = dt.datetime.combine(
        today - dt.timedelta(days=120), dt.time(), TZ
    ).isoformat()
    end = dt.datetime.combine(today + dt.timedelta(days=90), dt.time(), TZ).isoformat()
    events = ha.calendar_events(entity_id, start, end)
    write_artifact(f"calendar_{entity_id}.json", events)
    by_summary: dict[str, list[dict[str, Any]]] = {}
    for ev in events:
        by_summary.setdefault(ev["summary"], []).append(ev)

    for spec in specs.values():
        (trip,) = [e for e in by_summary.get(spec["title"], []) if "date" in e["start"]]
        assert trip["start"]["date"] == spec["start"].isoformat()
        assert trip["end"]["date"] == (spec["end"] + dt.timedelta(days=1)).isoformat()

    for key in ("current", "upcoming"):
        spec = specs[key]
        for title, begin, finish in timed_bookings(spec):
            (ev,) = by_summary.get(title, [None])
            assert ev is not None, f"missing booking {title!r}"
            assert local(ev["start"]["dateTime"]) == begin, title
            assert local(ev["end"]["dateTime"]) == finish, title
        hotel = spec["hotel"][0]
        (check_in,) = by_summary[f"Check-in: {hotel}"]
        (check_out,) = by_summary[f"Check-out: {hotel}"]
        assert local(check_in["start"]["dateTime"]) == at(spec["start"], "15:00")
        assert local(check_in["end"]["dateTime"]) == at(spec["start"], "15:30")
        assert local(check_out["start"]["dateTime"]) == at(spec["end"], "11:00")
        assert hotel not in by_summary, "date-only hotel bookings duplicate the stay"

    past = specs["past"]
    for title, _, _ in timed_bookings(past):
        assert title not in by_summary, (
            f"past trip booking {title!r} should not be listed"
        )
    for res in specs["current"]["extra_reservations"]:
        if res["day"] is None:
            assert res["title"] not in by_summary, "unscheduled bookings have no time"


def trip_map_points(ha: HomeAssistant, account: str) -> dict[str, dict[str, Any]]:
    """The TREK geo_location states (both sources) of one account by name."""
    resp = ha.get("/api/states")
    assert resp.ok, resp.text
    return {
        st["attributes"]["friendly_name"]: st
        for st in resp.json()
        if st["entity_id"].startswith("geo_location.")
        and st["attributes"].get("source") in ("trek", "trek_transport")
        and st["attributes"].get("account") == account
    }


def assert_trip_map(
    ha: HomeAssistant,
    account: str,
    specs: dict[str, dict[str, Any]],
    *,
    oauth: bool,
) -> dict[str, dict[str, Any]]:
    """The current trip's map points for the built-in map card.

    Both credential types show the located places and the stay. MCP adds the
    flight endpoints; ideas stay off until the option is turned on.
    """
    spec = specs["current"]
    hotel, address, lat, lng = spec["hotel"]
    expected = {
        f"Day {idx + 1}: {name}": ("place", plat, plng)
        for name, _, plat, plng, idx, _, _ in spec["places"]
        if idx is not None
    }
    expected[hotel] = ("stay", lat, lng)
    codes = (
        {code for fl in spec["flights"] for code in fl["meta"][2:]} if oauth else set()
    )
    points = wait_for(
        lambda: (
            (got := trip_map_points(ha, account))
            and len(got) >= len(expected) + len(codes)
            and got
        ),
        timeout=30,
        what="the trip map points",
    )
    write_artifact(f"trip-map-{'oauth' if oauth else 'api-key'}.json", points)
    located = {
        name: (
            st["attributes"]["kind"],
            pytest.approx(st["attributes"]["latitude"], abs=1e-4),
            pytest.approx(st["attributes"]["longitude"], abs=1e-4),
        )
        for name, st in points.items()
        if st["attributes"]["kind"] != "transport"
    }
    assert located == expected, sorted(points)
    # TREK names airport endpoints "<city> (<code>)" and swaps in the
    # position from its own airport database, hence the loose match.
    transport = {
        st["attributes"]["code"]: (
            pytest.approx(st["attributes"]["latitude"], abs=0.05),
            pytest.approx(st["attributes"]["longitude"], abs=0.05),
        )
        for st in points.values()
        if st["attributes"]["kind"] == "transport"
    }
    assert transport == {
        code: (seed.AIRPORTS[code][1], seed.AIRPORTS[code][2]) for code in codes
    }, sorted(points)

    for name, _, _, _, idx, start, end in spec["places"]:
        if idx is None:
            continue
        attrs = points[f"Day {idx + 1}: {name}"]["attributes"]
        assert attrs["trip"] == spec["title"], attrs
        assert attrs["day"] == idx + 1, attrs
        assert attrs["date"] == day_of(spec, idx).isoformat(), attrs
        assert attrs.get("time") == start, attrs
        assert attrs.get("end_time") == end, attrs
    stay = points[hotel]
    assert stay["attributes"]["icon"] == "mdi:bed", stay
    assert stay["attributes"]["address"] == address, stay
    assert float(stay["state"]) >= 0, stay
    for st in points.values():
        # Transport has its own source so the map card can leave it out of
        # its zoom and keep the destination in focus.
        if st["attributes"]["kind"] == "transport":
            assert st["attributes"]["source"] == "trek_transport", st
            assert st["attributes"]["icon"] == "mdi:airplane", st
            assert st["attributes"]["category"] == "flight", st
        else:
            assert st["attributes"]["source"] == "trek", st
    return points


def secrets(state: dict[str, Any], *entry_ids: str) -> dict[str, str]:
    found = {
        "api_key_full": state["api_keys"]["full"],
        "api_key_stats_only": state["api_keys"]["stats_only"],
        "machine_client_secret": state["oauth_machine_client"]["client_secret"],
        "admin_machine_client_secret": state["oauth_admin_machine_client"][
            "client_secret"
        ],
        "trek_session_admin": state["sessions"]["admin"],
        "trek_session_sso_user": state["sessions"]["sso_user"],
        "trek_admin_password": TREK_ADMIN_PASSWORD,
        "oidc_client_secret": OIDC_CLIENT_SECRET,
        "pocket_id_static_api_key": POCKET_ID_STATIC_API_KEY,
        "ha_owner_password": HA_OWNER["password"],
    }
    for entry_id in entry_ids:
        token = (stored_entry(entry_id) or {}).get("data", {}).get("token") or {}
        for field in ("access_token", "refresh_token"):
            if token.get(field):
                found[f"{entry_id}_{field}"] = token[field]
    return found


def capture_diagnostics(
    ha: HomeAssistant, shared: dict[str, Any], entry_id: str, label: str
) -> None:
    """Download now (the entry may be gone later); test (e) asserts."""
    status, diag = ha.diagnostics(entry_id)
    write_artifact(f"diagnostics_{label}.json", diag)
    shared["diagnostics"][label] = (entry_id, status, diag, secrets_snapshot(entry_id))


def secrets_snapshot(entry_id: str) -> dict[str, str]:
    token = (stored_entry(entry_id) or {}).get("data", {}).get("token") or {}
    return {
        f"{entry_id}_{k}": token[k]
        for k in ("access_token", "refresh_token")
        if token.get(k)
    }


def oauth_round_trip(
    ha: HomeAssistant, browser: Client, step: dict[str, Any]
) -> dict[str, Any]:
    """From HA's external step to the flow's next result."""
    assert step["type"] == "external", step
    callback, validate = approve_consent(browser, step["url"], sso_login)
    assert validate["client"]["name"], validate
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(callback).query))
    assert "code" in query and "state" in query, callback
    resp = follow_ha_callback(callback)
    assert resp.status_code == 200, resp.text
    # The callback moved the flow to "external_done"; the frontend then
    # fetches the flow (GET), which runs the next step.
    return ha.flow(step["flow_id"])


# --- tests


def test_ha_ready(ha: HomeAssistant) -> None:
    config = ha.get("/api/config").json()
    assert config["time_zone"] == HA_TZ.key
    assert "my" not in config["components"], "`my` would change the OAuth redirect URI"
    handlers = ha.get("/api/config/config_entries/flow_handlers").json()
    assert "trek" in handlers


def test_api_key_entry(
    ha: HomeAssistant,
    state: dict[str, Any],
    specs: dict[str, dict[str, Any]],
    trek_v1: dict[str, Any],
    shared: dict[str, Any],
) -> None:
    flow_id = run_user_step(ha)["flow_id"]
    form = ha.configure(flow_id, {"next_step_id": "api_key"})
    assert form["type"] == "form" and form["step_id"] == "api_key", form

    bad = ha.configure(flow_id, {"api_key": "trek_" + "0" * 48})
    assert bad["type"] == "form" and bad["errors"] == {"base": "invalid_auth"}, bad
    narrow = ha.configure(flow_id, {"api_key": state["api_keys"]["stats_only"]})
    assert narrow["type"] == "form" and narrow["errors"] == {"base": "missing_scope"}, (
        narrow
    )
    assert narrow["description_placeholders"]["scope"] == "trips", narrow

    created = ha.configure(flow_id, {"api_key": state["api_keys"]["full"]})
    assert created["type"] == "create_entry", created
    assert created["title"] == "TREK (127.0.0.1)", created
    entry_id = created["result"]["entry_id"]
    shared["api_key"] = entry_id

    entities = wait_loaded(ha, entry_id, CORE_KEYS)
    assert not (EXTRA_KEYS | DISABLED_EXTRA_KEYS) & set(ha.registry(entry_id)), (
        "extras need OAuth"
    )
    assert_disabled_by_default(ha, entry_id, DISABLED_CORE_KEYS)
    assert_core_entities(ha, entities, state, specs, trek_v1)
    assert_calendar(ha, entities["trips"], specs)
    assert_trip_map(ha, "TREK 127.0.0.1", specs, oauth=False)

    again = run_user_step(ha)["flow_id"]
    ha.configure(again, {"next_step_id": "api_key"})
    dup = ha.configure(again, {"api_key": state["api_keys"]["full"]})
    assert dup["type"] == "abort" and dup["reason"] == "already_configured", dup

    capture_diagnostics(ha, shared, entry_id, "api_key")


def test_client_credentials_entry(
    ha: HomeAssistant,
    state: dict[str, Any],
    specs: dict[str, dict[str, Any]],
    trek_v1: dict[str, Any],
    shared: dict[str, Any],
) -> None:
    machine = state["oauth_machine_client"]
    flow_id = run_user_step(ha)["flow_id"]
    form = ha.configure(flow_id, {"next_step_id": "client_credentials"})
    assert form["type"] == "form" and form["step_id"] == "client_credentials", form

    bad = ha.configure(
        flow_id, {"client_id": machine["client_id"], "client_secret": "trekcs_wrong"}
    )
    assert bad["type"] == "form" and bad["errors"] == {"base": "invalid_auth"}, bad

    created = ha.configure(
        flow_id,
        {"client_id": machine["client_id"], "client_secret": machine["client_secret"]},
    )
    assert created["type"] == "create_entry", created
    entry_id = created["result"]["entry_id"]
    shared["client_credentials"] = entry_id

    entities = wait_loaded(ha, entry_id, CORE_KEYS)
    assert_core_entities(ha, entities, state, specs, trek_v1)
    capture_diagnostics(ha, shared, entry_id, "client_credentials")

    # OAuth and machine-client entries share the unique ID <url>#<sub>, and the
    # machine client acts as the same TREK user as the OAuth login below.
    ha.remove_entry(entry_id)


def test_oauth_entry(
    ha: HomeAssistant,
    browser: Client,
    state: dict[str, Any],
    specs: dict[str, dict[str, Any]],
    trek_v1: dict[str, Any],
    shared: dict[str, Any],
) -> None:
    flow_id = run_user_step(ha)["flow_id"]
    step = ha.configure(flow_id, {"next_step_id": "oauth"})
    authorize = urllib.parse.urlsplit(step.get("url", ""))
    query = dict(urllib.parse.parse_qsl(authorize.query))
    assert query.get("redirect_uri") == f"{state['ha_redirect_uri']}", query
    assert query.get("code_challenge_method") == "S256", query

    created = oauth_round_trip(ha, browser, step)
    assert created["type"] == "create_entry", created
    sso = state["trek"]["sso_user"]
    assert created["title"] == f"TREK ({sso['username']})", created
    entry_id = created["result"]["entry_id"]
    shared["oauth"] = entry_id
    stored = wait_for(
        lambda: stored_entry(entry_id), timeout=30, what="HA to persist the OAuth entry"
    )
    assert stored["unique_id"] == f"{TREK_URL}#{sso['user_id']}", stored["unique_id"]

    wait_loaded(ha, entry_id, CORE_KEYS | EXTRA_KEYS)
    entities = enable_disabled_by_default(ha, entry_id, DISABLED_KEYS)
    assert set(entities) >= OAUTH_KEYS, sorted(entities)
    assert_core_entities(ha, entities, state, specs, trek_v1)
    assert_calendar(ha, entities["trips"], specs)

    assert_extra_entities(ha, entities, state, specs)
    assert_trip_map(ha, f"TREK {sso['username']}", specs, oauth=True)

    machine = state["oauth_machine_client"]
    cc = run_user_step(ha)["flow_id"]
    ha.configure(cc, {"next_step_id": "client_credentials"})
    dup = ha.configure(
        cc,
        {"client_id": machine["client_id"], "client_secret": machine["client_secret"]},
    )
    assert dup["type"] == "abort" and dup["reason"] == "already_configured", dup


def test_second_user_client_credentials_entry(
    ha: HomeAssistant, state: dict[str, Any], shared: dict[str, Any]
) -> None:
    """A machine client of another TREK user coexists with the OAuth entry."""
    machine = state["oauth_admin_machine_client"]
    flow_id = run_user_step(ha)["flow_id"]
    ha.configure(flow_id, {"next_step_id": "client_credentials"})
    created = ha.configure(
        flow_id,
        {"client_id": machine["client_id"], "client_secret": machine["client_secret"]},
    )
    assert created["type"] == "create_entry", created
    entry_id = created["result"]["entry_id"]
    shared["client_credentials_admin"] = entry_id
    stored = wait_for(
        lambda: stored_entry(entry_id), timeout=30, what="HA to persist the entry"
    )
    admin_id = state["trek"]["admin"]["user_id"]
    assert stored["unique_id"] == f"{TREK_URL}#{admin_id}", stored["unique_id"]
    entities = wait_loaded(ha, entry_id, CORE_KEYS)
    # The admin travels on the current trip as a member.
    assert ha.state(entities["trip_status"])["state"] == "travelling"


def reconfigure_sign_in(ha: HomeAssistant, entry_id: str) -> dict[str, Any]:
    """Start a reconfigure flow and pick "Sign in again"; returns the next step."""
    resp = ha.post(
        "/api/config/config_entries/flow",
        json={"handler": "trek", "entry_id": entry_id, "show_advanced_options": False},
        headers=FRONTEND_HEADERS,
    )
    assert resp.ok, f"reconfigure: {resp.status_code} {resp.text}"
    menu = resp.json()
    assert menu["type"] == "menu" and menu["step_id"] == "reconfigure", menu
    return ha.configure(menu["flow_id"], {"next_step_id": "reconfigure_sign_in"})


def scope_issue(ha: HomeAssistant, entry_id: str) -> dict[str, Any] | None:
    issues = ha.ws({"type": "repairs/list_issues"})["issues"]
    return next(
        (
            i
            for i in issues
            if i["domain"] == "trek" and i["issue_id"] == f"missing_scopes_{entry_id}"
        ),
        None,
    )


def live(state: dict[str, Any] | None) -> bool:
    """Return whether an entity is provided by the integration right now.

    Entities that are no longer created keep their registry entry, so Home
    Assistant shows them as restored and unavailable instead of removing them.
    """
    return state is not None and not state["attributes"].get("restored")


def test_oauth_unticked_scope(
    ha: HomeAssistant, browser: Client, shared: dict[str, Any]
) -> None:
    """Unticking a scope on TREK's consent page is reported, not silently lost."""
    entry_id = shared.get("oauth")
    if not entry_id:
        pytest.skip("OAuth entry was not created")
    before = stored_entry(entry_id)["data"]
    requested = before["oauth_client_scopes"]
    assert "reservations:read" in requested, requested
    booking_keys = ("next_reservation", "next_reservation_start")

    # TREK skips consent for a client that already holds it, so signing in
    # again must use a new client for the scopes to be selectable.
    step = reconfigure_sign_in(ha, entry_id)
    assert step["type"] == "external", step
    callback, validate = approve_consent(
        browser,
        step["url"],
        sso_login,
        scopes=[s for s in requested if s != "reservations:read"],
    )
    assert validate.get("consentRequired") is True, validate
    assert follow_ha_callback(callback).status_code == 200
    menu = ha.flow(step["flow_id"])
    assert menu["type"] == "menu" and menu["step_id"] == "missing_scopes_oauth", menu
    assert set(menu["menu_options"]) == {"scopes_continue", "scopes_sign_in"}, menu
    placeholders = menu["description_placeholders"]
    assert placeholders == {"scopes": "reservations:read"}, placeholders
    done = ha.configure(step["flow_id"], {"next_step_id": "scopes_continue"})
    assert done["type"] == "abort" and done["reason"] == "reconfigure_successful", done

    def narrowed() -> dict[str, Any] | None:
        token = stored_entry(entry_id)["data"]["token"]
        return token if "reservations:read" not in token["scope"].split() else None

    token = wait_for(narrowed, timeout=30, what="HA to store the narrowed token")
    assert "trips:read" in token["scope"].split(), token["scope"]
    after = stored_entry(entry_id)["data"]
    assert after["oauth_client_id"] != before["oauth_client_id"], after
    old_refresh = Client().post(
        f"{TREK_URL}/oauth/token",
        form={
            "grant_type": "refresh_token",
            "refresh_token": before["token"]["refresh_token"],
            "client_id": before["oauth_client_id"],
        },
    )
    assert old_refresh.status == 400, "the old refresh token must be revoked"
    entities = wait_loaded(ha, entry_id, CORE_KEYS)
    wait_for(
        lambda: all(not live(ha.state(entities[key])) for key in booking_keys),
        timeout=60,
        what="the booking sensors to be dropped",
    )
    assert ha.state(entities["trips"]) is not None
    issue = wait_for(
        lambda: scope_issue(ha, entry_id), timeout=30, what="the missing scope issue"
    )
    assert issue["is_fixable"] and issue["severity"] == "warning", issue
    assert issue["translation_placeholders"]["scopes"] == "reservations:read", issue
    _, diag = ha.diagnostics(entry_id)
    assert diag["data"]["snapshot"]["missing_scopes"] == ["reservations:read"], diag

    # Sign in again with every scope: the issue goes and the sensors return.
    step = reconfigure_sign_in(ha, entry_id)
    callback, validate = approve_consent(browser, step["url"], sso_login)
    assert validate.get("consentRequired") is True, validate
    assert follow_ha_callback(callback).status_code == 200
    done = ha.flow(step["flow_id"])
    assert done["type"] == "abort" and done["reason"] == "reconfigure_successful", done
    entities = wait_loaded(ha, entry_id, CORE_KEYS)
    wait_for(
        lambda: (
            all(live(ha.state(entities[key])) for key in booking_keys)
            and scope_issue(ha, entry_id) is None
        ),
        timeout=60,
        what="booking sensors back and the issue gone",
    )
    # Home Assistant saves entries with a delay; later tests read the file.
    wait_for(
        lambda: (
            (data := stored_entry(entry_id)["data"])["oauth_client_id"]
            != after["oauth_client_id"]
            and "reservations:read" in data["token"]["scope"].split()
        ),
        timeout=30,
        what="HA to persist the new client and token",
    )


def test_oauth_revocation_starts_reauth(
    ha: HomeAssistant, browser: Client, state: dict[str, Any], shared: dict[str, Any]
) -> None:
    entry_id = shared.get("oauth")
    if not entry_id:
        pytest.skip("OAuth entry was not created")
    stored = wait_for(
        lambda: stored_entry(entry_id), timeout=30, what="HA to persist the OAuth entry"
    )
    data = stored["data"]
    assert data["auth_kind"] == "oauth"
    client_id = data["oauth_client_id"]
    for kind in ("refresh_token", "access_token"):
        resp = Client().post(
            f"{TREK_URL}/oauth/revoke",
            form={"token": data["token"][kind], "client_id": client_id},
        )
        assert resp.status == 200, resp.text
    status_entity = ha.entities(entry_id)["trip_status"]
    ha.service("homeassistant", "update_entity", {"entity_id": status_entity})

    def reauth_flow() -> dict[str, Any] | None:
        return next(
            (
                f
                for f in ha.flows_in_progress()
                if f["context"].get("source") == "reauth"
                and f["context"].get("entry_id") == entry_id
            ),
            None,
        )

    flow = wait_for(
        reauth_flow, timeout=60, what="a reauth flow after revoking the grant"
    )
    assert ha.state(status_entity)["state"] == "unavailable"

    step = ha.configure(flow["flow_id"])
    if step["type"] == "form":
        assert step["step_id"] == "reauth_confirm", step
        step = ha.configure(flow["flow_id"])
    done = oauth_round_trip(ha, browser, step)
    assert done["type"] == "abort" and done["reason"] == "reauth_successful", done

    wait_for(
        lambda: (
            ha.entry(entry_id)["state"] == "loaded"
            and (st := ha.state(status_entity)) is not None
            and st["state"] == "travelling"
        ),
        timeout=90,
        what="the OAuth entry to recover after reauth",
    )
    fresh = wait_for(
        lambda: (
            (e := stored_entry(entry_id))
            and e["data"]["token"]["refresh_token"] != data["token"]["refresh_token"]
            and e
        ),
        timeout=30,
        what="HA to persist the new tokens",
    )
    assert fresh["data"]["oauth_client_id"] == client_id, (
        "reauth must reuse the registered client"
    )
    capture_diagnostics(ha, shared, entry_id, "oauth")


def test_token_rotation_across_restarts(
    ha: HomeAssistant,
    state: dict[str, Any],
    specs: dict[str, dict[str, Any]],
    trek_v1: dict[str, Any],
    shared: dict[str, Any],
) -> None:
    """SC-006: an expired access token is refreshed when HA starts.

    TREK issues one-hour access tokens, so a restart after a while must
    refresh (and rotate the refresh token) without asking to reauthenticate.
    """
    entry_id = shared.get("oauth")
    if not entry_id:
        pytest.skip("OAuth entry was not created")
    others = [shared[k] for k in ("client_credentials_admin",) if shared.get(k)]
    for cycle in range(1, 4):
        # Only HA restarts; TREK must keep running (shared network namespace).
        run("docker", "compose", "stop", "homeassistant")
        before = expire_stored_token(entry_id)
        run("docker", "compose", "start", "homeassistant")
        ha.wait_running()

        entities = wait_loaded(ha, entry_id, OAUTH_KEYS)
        assert_core_entities(ha, entities, state, specs, trek_v1)
        assert_extra_entities(ha, entities, state, specs)
        stored = wait_for(
            lambda old=before: (
                (e := stored_entry(entry_id))
                and e["data"]["token"]["refresh_token"] != old
                and e
            ),
            timeout=30,
            what=f"a rotated refresh token after restart {cycle}",
        )
        assert stored["data"]["token"]["expires_at"] > time.time(), cycle
        assert not ha.reauth_flows(), f"reauth requested after restart {cycle}"
        for other in others:
            wait_loaded(ha, other, CORE_KEYS)


def test_outage_recovery(
    ha: HomeAssistant,
    state: dict[str, Any],
    specs: dict[str, dict[str, Any]],
    trek_v1: dict[str, Any],
    shared: dict[str, Any],
) -> None:
    """SC-005: entities go unavailable while TREK is down and then recover."""
    entry_ids = [
        shared[k]
        for k in ("api_key", "oauth", "client_credentials_admin")
        if shared.get(k)
    ]
    if not entry_ids:
        pytest.skip("no entries were created")
    entities = {entry_id: ha.entities(entry_id) for entry_id in entry_ids}
    statuses = [e["trip_status"] for e in entities.values()]

    def states(entry_id: str) -> dict[str, str]:
        return {
            key: (ha.state(eid) or {}).get("state", "missing")
            for key, eid in entities[entry_id].items()
        }

    # Pausing freezes TREK but keeps the network namespace HA shares with it;
    # requests hang until the integration's timeout instead of failing fast.
    run("docker", "pause", TREK_CONTAINER)
    try:
        ha.request_update(statuses)

        def all_unavailable() -> bool:
            return all(
                set(states(entry_id).values()) == {"unavailable"}
                for entry_id in entry_ids
            )

        try:
            wait_for(all_unavailable, timeout=180, interval=3, what="unavailable")
        except AssertionError:
            pytest.fail(
                f"not all entities unavailable: {[states(e) for e in entry_ids]}"
            )
        assert not ha.reauth_flows(), "an outage must not ask to reauthenticate"
    finally:
        run("docker", "unpause", TREK_CONTAINER)

    ha.request_update(statuses)
    for entry_id in entry_ids:
        keys = set(entities[entry_id])
        recovered = wait_loaded(ha, entry_id, keys)
        wait_for(
            lambda e=entry_id: "unavailable" not in states(e).values(),
            timeout=90,
            what=f"every entity of {entry_id} to recover",
        )
        if entry_id != shared.get("client_credentials_admin"):
            assert_core_entities(ha, recovered, state, specs, trek_v1)
        if entry_id == shared.get("oauth"):
            assert_extra_entities(ha, recovered, state, specs)
        assert ha.entry(entry_id)["state"] == "loaded"
    assert not ha.reauth_flows(), "an outage must not ask to reauthenticate"


def test_diagnostics_have_no_secrets(
    ha: HomeAssistant, state: dict[str, Any], shared: dict[str, Any]
) -> None:
    for label in ("api_key", "oauth", "client_credentials_admin"):
        entry_id = shared.get(label)
        if entry_id and label not in shared["diagnostics"]:
            capture_diagnostics(ha, shared, entry_id, label)
    assert shared["diagnostics"], "no entries were created"
    base = secrets(state)
    problems = []
    for label, (entry_id, status, diag, tokens) in shared["diagnostics"].items():
        if status != 200:
            problems.append(f"{label}: HTTP {status} (no diagnostics platform?)")
            continue
        leaked = secrets_in(diag, {**base, **tokens, **secrets_snapshot(entry_id)})
        if leaked:
            problems.append(f"{label}: leaks {leaked}")
        if not diag.get("data"):
            problems.append(f"{label}: empty data")
            continue
        version = (diag["data"].get("client") or {}).get("server_version")
        if version != TREK_VERSION:
            problems.append(f"{label}: client.server_version={version!r}")
    assert not problems, problems
