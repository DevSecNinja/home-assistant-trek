"""Helpers for test_e2e.py: a Home Assistant REST/websocket client and the
TREK pieces a browser would do (OAuth consent, MCP calls for expected values).

Uses ``requests`` and ``aiohttp`` from the project's virtualenv; TREK and
Pocket ID calls reuse the stdlib client in e2elib.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import json
import os
import queue
import subprocess
import threading
import time
import urllib.parse
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import aiohttp
import requests
from e2elib import HA_URL, HERE, TREK_URL, Client, check

HA_CLIENT_ID = f"{HA_URL}/"
HA_OWNER = {
    "name": "E2E Owner",
    "username": "e2e-owner",
    # Throwaway owner of the loopback-only E2E container.
    "password": "HaTrek-E2E-ha-pw-1",  # gitleaks:allow
}
# The frontend sends this header; HA derives the OAuth redirect URI from it
# when the `my` integration is not loaded.
FRONTEND_HEADERS = {"HA-Frontend-Base": HA_URL}
HA_STORAGE = Path(os.environ.get("HATREK_E2E_HA_CONFIG", HERE / "config")) / ".storage"
TIMEOUT = 30
TREK_CONTAINER = "hatrek-e2e-trek"


def wait_for(
    probe: Callable[[], Any],
    *,
    timeout: float = 60,
    interval: float = 1,
    what: str = "condition",
) -> Any:
    """Poll ``probe`` until it returns something truthy."""
    deadline = time.monotonic() + timeout
    last: Any = None
    while time.monotonic() < deadline:
        last = probe()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(
        f"timed out after {timeout}s waiting for {what}; last={last!r}"
    )


class HomeAssistant:
    """Minimal Home Assistant API client authenticated as the owner."""

    def __init__(self, token: str) -> None:
        self.token = token
        self.http = requests.Session()
        self.http.headers["Authorization"] = f"Bearer {token}"

    # --- auth

    @classmethod
    def connect(cls, state: dict[str, Any]) -> HomeAssistant:
        """Onboard on first use, then reuse a long-lived token kept in state."""
        cached = state.get("home_assistant", {}).get("token")
        if (
            cached
            and requests.get(
                f"{HA_URL}/api/",
                headers={"Authorization": f"Bearer {cached}"},
                timeout=TIMEOUT,
            ).ok
        ):
            return cls(cached)
        resp = requests.get(f"{HA_URL}/api/onboarding", timeout=TIMEOUT)
        if resp.status_code == 404:
            # Once onboarded, HA stops registering the onboarding views on
            # its next start.
            steps = []
        else:
            resp.raise_for_status()
            steps = resp.json()
        user_done = next((s["done"] for s in steps if s["step"] == "user"), True)
        if not user_done:
            resp = requests.post(
                f"{HA_URL}/api/onboarding/users",
                json={"client_id": HA_CLIENT_ID, "language": "en", **HA_OWNER},
                timeout=TIMEOUT,
            )
            resp.raise_for_status()
            access = cls._token(resp.json()["auth_code"])
            ha = cls(access)
            for step, body in (
                ("core_config", {}),
                ("analytics", {}),
                (
                    "integration",
                    {"client_id": HA_CLIENT_ID, "redirect_uri": HA_CLIENT_ID},
                ),
            ):
                r = ha.http.post(
                    f"{HA_URL}/api/onboarding/{step}", json=body, timeout=TIMEOUT
                )
                assert r.status_code in (200, 403), (
                    f"onboarding {step}: {r.status_code} {r.text}"
                )
        else:
            ha = cls(cls._token(cls._login_code()))
        token = ha.ws(
            {
                "type": "auth/long_lived_access_token",
                "client_name": "hatrek-e2e",
                "lifespan": 365,
            }
        )
        state["home_assistant"] = {"url": HA_URL, **HA_OWNER, "token": token}
        return cls(token)

    @staticmethod
    def _login_code() -> str:
        flow = requests.post(
            f"{HA_URL}/auth/login_flow",
            json={
                "client_id": HA_CLIENT_ID,
                "handler": ["homeassistant", None],
                "redirect_uri": HA_CLIENT_ID,
            },
            timeout=TIMEOUT,
        ).json()
        result = requests.post(
            f"{HA_URL}/auth/login_flow/{flow['flow_id']}",
            json={
                "client_id": HA_CLIENT_ID,
                "username": HA_OWNER["username"],
                "password": HA_OWNER["password"],
            },
            timeout=TIMEOUT,
        ).json()
        assert result.get("type") == "create_entry", result
        return result["result"]

    @staticmethod
    def _token(code: str) -> str:
        resp = requests.post(
            f"{HA_URL}/auth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": HA_CLIENT_ID,
            },
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()["access_token"]

    # --- transport

    def get(self, path: str, **kw: Any) -> requests.Response:
        return self.http.get(f"{HA_URL}{path}", timeout=TIMEOUT, **kw)

    def post(self, path: str, **kw: Any) -> requests.Response:
        return self.http.post(f"{HA_URL}{path}", timeout=TIMEOUT, **kw)

    def delete(self, path: str, **kw: Any) -> requests.Response:
        return self.http.delete(f"{HA_URL}{path}", timeout=TIMEOUT, **kw)

    def wait_running(self, timeout: float = 180) -> None:
        """Wait until HA answers again and has finished starting."""

        def running() -> bool:
            try:
                resp = self.get("/api/config")
            except requests.RequestException:
                return False
            return resp.ok and resp.json().get("state") == "RUNNING"

        wait_for(running, timeout=timeout, interval=2, what="Home Assistant to start")

    def ws(self, *commands: dict[str, Any]) -> Any:
        """Run websocket commands; return the last result (raise on error)."""
        return asyncio.run(self._ws(list(commands)))

    async def _ws(self, commands: list[dict[str, Any]]) -> Any:
        async with (
            aiohttp.ClientSession() as session,
            session.ws_connect(
                f"{HA_URL}/api/websocket", timeout=aiohttp.ClientWSTimeout(ws_close=10)
            ) as ws,
        ):
            assert (await ws.receive_json())["type"] == "auth_required"
            await ws.send_json({"type": "auth", "access_token": self.token})
            auth = await ws.receive_json()
            assert auth["type"] == "auth_ok", auth
            result: Any = None
            for msg_id, command in enumerate(commands, start=1):
                await ws.send_json({"id": msg_id, **command})
                while True:
                    msg = await asyncio.wait_for(ws.receive_json(), TIMEOUT)
                    if msg.get("id") == msg_id and msg.get("type") == "result":
                        break
                if not msg["success"]:
                    raise AssertionError(
                        f"websocket {command['type']} failed: {msg['error']}"
                    )
                result = msg["result"]
            return result

    # --- config entries and flows

    def entries(self) -> list[dict[str, Any]]:
        resp = self.get("/api/config/config_entries/entry", params={"domain": "trek"})
        resp.raise_for_status()
        return resp.json()

    def entry(self, entry_id: str) -> dict[str, Any]:
        return next(e for e in self.entries() if e["entry_id"] == entry_id)

    def remove_entry(self, entry_id: str) -> None:
        self.delete(f"/api/config/config_entries/entry/{entry_id}").raise_for_status()

    def flows_in_progress(self) -> list[dict[str, Any]]:
        return [
            f
            for f in self.ws({"type": "config_entries/flow/progress"})
            if f["handler"] == "trek"
        ]

    def abort_flow(self, flow_id: str) -> None:
        self.delete(f"/api/config/config_entries/flow/{flow_id}")

    def start_flow(self) -> dict[str, Any]:
        resp = self.post(
            "/api/config/config_entries/flow",
            json={"handler": "trek", "show_advanced_options": False},
            headers=FRONTEND_HEADERS,
        )
        assert resp.ok, f"start flow: {resp.status_code} {resp.text}"
        return resp.json()

    def configure(
        self, flow_id: str, user_input: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        resp = self.post(
            f"/api/config/config_entries/flow/{flow_id}",
            json=user_input or {},
            headers=FRONTEND_HEADERS,
        )
        assert resp.ok, f"configure flow: {resp.status_code} {resp.text}"
        return resp.json()

    def flow(self, flow_id: str) -> dict[str, Any]:
        resp = self.get(
            f"/api/config/config_entries/flow/{flow_id}", headers=FRONTEND_HEADERS
        )
        assert resp.ok, f"get flow: {resp.status_code} {resp.text}"
        return resp.json()

    # --- entities and services

    def registry(self, entry_id: str) -> dict[str, dict[str, Any]]:
        """Map entity key (unique ID suffix) to registry entry for one entry."""
        registry = self.ws({"type": "config/entity_registry/list"})
        prefix = f"{entry_id}_"
        return {
            e["unique_id"].removeprefix(prefix): e
            for e in registry
            if e["config_entry_id"] == entry_id and e["unique_id"].startswith(prefix)
        }

    def entities(self, entry_id: str) -> dict[str, str]:
        """Map entity key to entity_id for the enabled entities of one entry.

        Disabled entities have no state, so they are left out, as the cards do.
        """
        return {
            key: e["entity_id"]
            for key, e in self.registry(entry_id).items()
            if not e.get("disabled_by")
        }

    def enable_entities(self, entity_ids: list[str]) -> Any:
        """Enable entities; Home Assistant reloads their entry 30 s later."""
        return self.ws(
            *(
                {
                    "type": "config/entity_registry/update",
                    "entity_id": entity_id,
                    "disabled_by": None,
                }
                for entity_id in entity_ids
            )
        )

    def state(self, entity_id: str) -> dict[str, Any] | None:
        resp = self.get(f"/api/states/{entity_id}")
        return resp.json() if resp.ok else None

    def service(
        self, domain: str, service: str, data: dict[str, Any], *, response: bool = False
    ) -> Any:
        path = f"/api/services/{domain}/{service}" + (
            "?return_response" if response else ""
        )
        resp = self.post(path, json=data)
        assert resp.ok, f"{domain}.{service}: {resp.status_code} {resp.text}"
        return resp.json()

    def request_update(self, entity_ids: list[str], wait: float = 5) -> None:
        """Ask HA to refresh entities without waiting for slow requests.

        HA keeps running the (blocking) service call if the client gives up.
        """
        with contextlib.suppress(requests.Timeout):
            self.http.post(
                f"{HA_URL}/api/services/homeassistant/update_entity",
                json={"entity_id": entity_ids},
                timeout=wait,
            )

    def reauth_flows(self, entry_id: str | None = None) -> list[dict[str, Any]]:
        return [
            f
            for f in self.flows_in_progress()
            if f["context"].get("source") == "reauth"
            and entry_id in (None, f["context"].get("entry_id"))
        ]

    def calendar_events(
        self, entity_id: str, start: str, end: str
    ) -> list[dict[str, Any]]:
        resp = self.get(
            f"/api/calendars/{entity_id}", params={"start": start, "end": end}
        )
        assert resp.ok, f"calendar {entity_id}: {resp.status_code} {resp.text}"
        return resp.json()

    def diagnostics(self, entry_id: str) -> tuple[int, Any]:
        """Download an entry's diagnostics: (HTTP status, JSON or text)."""
        resp = self.get(f"/api/diagnostics/config_entry/{entry_id}")
        try:
            return resp.status_code, resp.json()
        except ValueError:
            return resp.status_code, resp.text


class PushChannel:
    """A Companion app's local push channel, as the app keeps it open.

    Subscribes to ``mobile_app/push_notification_channel`` for one webhook ID
    on a background thread and collects the notifications Home Assistant
    sends while the ``with`` block runs.
    """

    def __init__(self, ha: HomeAssistant, webhook_id: str) -> None:
        self._token = ha.token
        self._webhook_id = webhook_id
        self._received: queue.Queue[dict[str, Any]] = queue.Queue()
        self._ready = threading.Event()
        self._stop = asyncio.Event()
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._error: BaseException | None = None

    def __enter__(self) -> PushChannel:
        self._thread.start()
        if not self._ready.wait(TIMEOUT):
            raise AssertionError("the push channel did not open")
        self._raise()
        return self

    def __exit__(self, *exc: object) -> None:
        if self._thread.is_alive():
            self._loop.call_soon_threadsafe(self._stop.set)
            self._thread.join(TIMEOUT)

    def next(self, timeout: float) -> dict[str, Any] | None:
        """The next notification, or None if none arrives in time."""
        try:
            return self._received.get(timeout=timeout)
        except queue.Empty:
            self._raise()
            return None

    def _raise(self) -> None:
        if self._error is not None:
            raise AssertionError(f"push channel failed: {self._error!r}")

    def _run(self) -> None:
        try:
            self._loop.run_until_complete(self._listen())
        except BaseException as err:  # reported by next()
            self._error = err
        finally:
            self._ready.set()
            self._loop.close()

    async def _listen(self) -> None:
        async with (
            aiohttp.ClientSession() as session,
            session.ws_connect(f"{HA_URL}/api/websocket") as ws,
        ):
            assert (await ws.receive_json())["type"] == "auth_required"
            await ws.send_json({"type": "auth", "access_token": self._token})
            assert (await ws.receive_json())["type"] == "auth_ok"
            await ws.send_json(
                {
                    "id": 1,
                    "type": "mobile_app/push_notification_channel",
                    "webhook_id": self._webhook_id,
                    "support_confirm": False,
                }
            )
            result = await asyncio.wait_for(ws.receive_json(), TIMEOUT)
            assert result.get("success"), result
            self._ready.set()
            stop = asyncio.ensure_future(self._stop.wait())
            while True:
                receive = asyncio.ensure_future(ws.receive())
                await asyncio.wait({receive, stop}, return_when=asyncio.FIRST_COMPLETED)
                if stop.done():
                    receive.cancel()
                    return
                msg = receive.result()
                if msg.type is not aiohttp.WSMsgType.TEXT:
                    raise AssertionError(f"Home Assistant closed the channel: {msg}")
                data = msg.json()
                if data.get("id") == 1 and data.get("type") == "event":
                    self._received.put(data["event"])


def stored_entry(entry_id: str) -> dict[str, Any] | None:
    """Read an entry (with its secrets) from HA's storage on the bind mount."""
    path = HA_STORAGE / "core.config_entries"
    if not path.exists():
        return None
    entries = json.loads(path.read_text())["data"]["entries"]
    return next((e for e in entries if e["entry_id"] == entry_id), None)


_EXPIRE_TOKEN = """
import json, sys, time
path = "/config/.storage/core.config_entries"
with open(path) as f:
    raw = json.load(f)
entry = next(e for e in raw["data"]["entries"] if e["entry_id"] == sys.argv[1])
token = entry["data"]["token"]
token["expires_at"] = time.time() - 3600
with open(path, "w") as f:
    f.write(json.dumps(raw, indent=2) + "\\n")
print(token["refresh_token"])
"""


@functools.cache
def ha_image() -> str:
    """The pinned Home Assistant image from compose.yaml."""
    config = json.loads(run("docker", "compose", "config", "--format", "json"))
    return config["services"]["homeassistant"]["image"]


def in_ha_config(entrypoint: str, *args: str) -> str:
    """Run a command as root in a throwaway container with HA's config dir.

    HA runs as root, so with rootful Docker the files it writes there are
    root-owned and the host user cannot change them. Same approach as
    ``clear_ha_config`` in run.sh.
    """
    return run(
        "docker",
        "run",
        "--rm",
        "--network=none",
        "--security-opt=no-new-privileges:true",
        f"--volume={HA_STORAGE.parent.resolve()}:/config",
        f"--entrypoint={entrypoint}",
        ha_image(),
        *args,
    )


def expire_stored_token(entry_id: str) -> str:
    """Mark an OAuth entry's access token expired; HA must be stopped.

    Returns the stored refresh token so callers can check it was rotated.
    """
    return in_ha_config("python3", "-c", _EXPIRE_TOKEN, entry_id).strip()


def run(*cmd: str) -> str:
    """Run docker/compose from tests/e2e; raise with stderr on failure."""
    proc = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, check=False)  # noqa: S603
    assert proc.returncode == 0, f"{' '.join(cmd)}: {proc.stderr.strip()}"
    return proc.stdout


def approve_consent(
    browser: Client,
    authorize_url: str,
    login: Callable[[Client], Any],
    *,
    scopes: Iterable[str] | None = None,
) -> tuple[str, dict]:
    """Act as the user's browser on TREK: authorize, log in if asked, approve.

    ``scopes`` approves only those scopes, as if the user unticked the others
    on the consent page. Returns HA's callback URL
    (``redirect_uri?code=...&state=...``) and the logged-in validate response.
    """
    assert authorize_url.startswith(f"{TREK_URL}/oauth/authorize?"), authorize_url
    hop = browser.get(authorize_url)
    assert hop.status == 302 and hop.location, (
        f"authorize: {hop.status} {hop.text[:300]}"
    )
    consent = urllib.parse.urlsplit(hop.location)
    assert consent.path == "/oauth/consent", hop.location
    params = dict(urllib.parse.parse_qsl(consent.query))
    # The consent SPA adds response_type itself (the redirect drops it).
    query = urllib.parse.urlencode({"response_type": "code", **params})
    validate_url = f"{TREK_URL}/api/oauth/authorize/validate?{query}"
    validate = check(browser.get(validate_url), 200)
    if validate.get("loginRequired"):
        login(browser)
        validate = check(browser.get(validate_url), 200)
    assert validate.get("valid") and not validate.get("loginRequired"), validate
    if scopes is not None:
        params["scope"] = " ".join(scopes)
    approved = check(
        browser.post(
            f"{TREK_URL}/api/oauth/authorize", json_body={**params, "approved": True}
        ),
        200,
    )
    return approved["redirect"], validate


def follow_ha_callback(callback_url: str) -> requests.Response:
    """Load HA's /auth/external/callback the way the popup window would."""
    assert callback_url.startswith(f"{HA_URL}/auth/external/callback?"), callback_url
    return requests.get(callback_url, timeout=TIMEOUT, allow_redirects=False)


def machine_token(client_id: str, client_secret: str, scope: str) -> str:
    resp = Client().post(
        f"{TREK_URL}/oauth/token",
        form={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": scope,
        },
    )
    return check(resp, 200)["access_token"]


def mcp_tool(access_token: str, tool: str, arguments: dict[str, Any]) -> Any:
    """Call one TREK MCP tool and return its decoded JSON result."""
    base = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-06-18",
    }
    client = Client()

    def rpc(body: dict[str, Any], session: str | None) -> tuple[Any, str | None]:
        headers = {**base, **({"Mcp-Session-Id": session} if session else {})}
        resp = client.post(f"{TREK_URL}/mcp", json_body=body, headers=headers)
        assert resp.status in (200, 202), (
            f"MCP {body.get('method')}: {resp.status} {resp.text[:300]}"
        )
        data = next(
            (ln[6:] for ln in resp.text.splitlines() if ln.startswith("data: ")), None
        )
        return (json.loads(data) if data else None), resp.headers.get(
            "mcp-session-id", session
        )

    _, session = rpc(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "hatrek-e2e-test", "version": "1"},
            },
        },
        None,
    )
    rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, session)
    result, _ = rpc(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        },
        session,
    )
    client.delete(f"{TREK_URL}/mcp", headers={**base, "Mcp-Session-Id": session or ""})
    content = result["result"]
    assert not content.get("isError"), content
    return json.loads(content["content"][0]["text"])


def secrets_in(obj: Any, secrets: dict[str, str]) -> list[str]:
    """Names of the secrets whose value appears anywhere in ``obj``."""
    blob = json.dumps(obj)
    return sorted(name for name, value in secrets.items() if value and value in blob)


def write_artifact(name: str, data: Any) -> Path:
    path = HERE / ".artifacts" / "ha" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str) + "\n")
    return path
