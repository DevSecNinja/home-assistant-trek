#!/usr/bin/env python3
"""Probe TREK's integration surfaces and record what it really does.

Run after ``seed.py``. Exercises the public REST API (/api/v1), its error
cases, the OAuth 2.1 authorization server (discovery, DCR, authorization code
+ PKCE through Pocket ID SSO, refresh, client_credentials, revoke) and the MCP
endpoint (streamable HTTP). Sanitized responses are written as fixtures to
``tests/fixtures/trek/``; a sanitized transcript of every exchange goes to
``tests/e2e/.artifacts/probe-report.json`` (gitignored).

Pass ``--no-wait`` to skip the 31 second wait that checks the refresh token
rotation grace period.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
from typing import Any

from e2elib import (
    FIXTURES_DIR,
    HERE,
    TREK_URL,
    Client,
    Response,
    check,
    load_state,
    pkce_pair,
    save_state,
    trek_login,
    trek_sso_login,
)

HA_REDIRECT_URI = "http://127.0.0.1:18123/auth/external/callback"
MCP_URL = f"{TREK_URL}/mcp"
MCP_PROTOCOL_VERSION = "2025-06-18"
# Everything an HA integration plausibly reads; TREK narrows it to what the
# client may have.
HA_SCOPES = (
    "trips:read places:read atlas:read packing:read todos:read budget:read "
    "reservations:read collab:read notifications:read vacay:read journey:read"
)
# MCP tools that make TREK call third-party services, which this probe avoids.
EXTERNAL_TOOL_HINTS = (
    "weather",
    "geo",
    "search",
    "route",
    "directions",
    "photo",
    "maps",
    "airport",
    "flight_status",
    "holiday",
)
# Read tools a Home Assistant integration is likely to use; these become fixtures.
# Every other read tool's response lands in .artifacts/mcp/ only.
FIXTURE_TOOLS = {
    "get_atlas_stats",
    "get_budget_per_person",
    "get_settlement_summary",
    "get_trip_summary",
    "get_trip_warnings",
    "get_unread_notification_count",
    "list_accommodations",
    "list_bucket_list",
    "list_budget_items",
    "list_notifications",
    "list_packing_bags",
    "list_packing_items",
    "list_places",
    "list_reservations",
    "list_todos",
    "list_trip_members",
    "list_trips",
    "list_upcoming_reservations",
    "list_visited_regions",
}
SENSITIVE_FORM_FIELDS = {
    "code",
    "code_verifier",
    "client_secret",
    "refresh_token",
    "token",
}
INTERESTING_HEADERS = (
    "content-type",
    "cache-control",
    "www-authenticate",
    "mcp-session-id",
    "retry-after",
    "location",
    "access-control-allow-origin",
)

REPORT: dict[str, Any] = {}
SECRETS: dict[str, str] = {}
PATTERNS = [
    (re.compile(r"trekoa_[A-Za-z0-9_-]+"), "trekoa_<redacted-access-token>"),
    (re.compile(r"trekrf_[A-Za-z0-9_-]+"), "trekrf_<redacted-refresh-token>"),
    (re.compile(r"trekcs_[A-Za-z0-9_-]+"), "trekcs_<redacted-client-secret>"),
    (re.compile(r"trek_[0-9a-f]{48}"), "trek_<redacted-api-key>"),
    (
        re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
        "<redacted-jwt>",
    ),
    (re.compile(r"pid_ac_[A-Za-z0-9_.-]+"), "pid_ac_<redacted-code>"),
    (re.compile(r"(?<=[?&]code=)[^&\s\"]+"), "<redacted-code>"),
    (re.compile(r"(?<=[?&]oidc_code=)[^&\s\"]+"), "<redacted-oidc-code>"),
    (re.compile(r"(?<=[?&]state=)[^&\s\"]+"), "<state>"),
    (re.compile(r"(?<=[?&]code_challenge=)[^&\s\"]+"), "<code-challenge>"),
]


def log(msg: str) -> None:
    print(f"[probe] {msg}", flush=True)


def sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: sanitize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize(v) for v in value]
    if isinstance(value, str):
        for secret, placeholder in SECRETS.items():
            if secret:
                value = value.replace(secret, placeholder)
        for pattern, placeholder in PATTERNS:
            value = pattern.sub(placeholder, value)
    return value


def record(
    name: str,
    resp: Response,
    *,
    request: dict[str, Any] | None = None,
    body: Any = None,
) -> dict[str, Any]:
    entry = {
        "request": request or {"url": resp.url},
        "status": resp.status,
        "headers": {
            k: v
            for k, v in resp.headers.items()
            if k in INTERESTING_HEADERS or k.startswith(("x-ratelimit", "ratelimit"))
        },
        "body": resp.json() if body is None else body,
    }
    REPORT[name] = sanitize(entry)
    return entry


def fixture(name: str, data: Any) -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    (FIXTURES_DIR / f"{name}.json").write_text(
        json.dumps(sanitize(data), indent=2, ensure_ascii=False) + "\n"
    )


def error_fixture(name: str, entry: dict[str, Any]) -> None:
    fixture(
        f"error_{name}",
        {"status": entry["status"], "headers": entry["headers"], "body": entry["body"]},
    )


# --- REST /api/v1


def probe_rest(state: dict[str, Any], session_jwt: str) -> None:
    full = state["api_keys"]["full"]
    narrow = state["api_keys"]["stats_only"]
    trips = state["trips"]
    c = Client()
    bearer = {"Authorization": f"Bearer {full}"}

    r = c.get(f"{TREK_URL}/api/v1/trips", headers=bearer)
    if r.status == 429:
        log("v1 rate limit still active from a previous run; waiting 61s")
        time.sleep(61)
        r = c.get(f"{TREK_URL}/api/v1/trips", headers=bearer)
    record("v1_trips_bearer", r)
    fixture("api_v1_trips", check(r, 200))
    log(f"/api/v1/trips -> {r.status}, {len(r.json()['trips'])} trips")

    r2 = c.get(f"{TREK_URL}/api/v1/trips", headers={"X-API-Key": full})
    record(
        "v1_trips_x_api_key",
        r2,
        body={"same_as_bearer": r2.json() == r.json(), "status": r2.status},
    )

    detail = check(
        r := c.get(f"{TREK_URL}/api/v1/trips/{trips['current']}", headers=bearer), 200
    )
    record("v1_trip_detail_current", r)
    fixture("api_v1_trip_detail", detail)
    for key in ("upcoming", "past"):
        r = c.get(f"{TREK_URL}/api/v1/trips/{trips[key]}", headers=bearer)
        record(f"v1_trip_detail_{key}", r)
        fixture(f"api_v1_trip_detail_{key}", check(r, 200))
    for include in (
        "days",
        "travellers",
        "reservations,accommodations",
        "days,places,notes,reservations,accommodations,travellers",
    ):
        r = c.get(
            f"{TREK_URL}/api/v1/trips/{trips['current']}?include={include}",
            headers=bearer,
        )
        record(
            f"v1_trip_detail_include_{include}",
            r,
            body={
                "status": r.status,
                "top_level_keys": sorted((r.json() or {}).keys()),
            },
        )

    r = c.get(f"{TREK_URL}/api/v1/bucket-list", headers=bearer)
    record("v1_bucket_list", r)
    fixture("api_v1_bucket_list", check(r, 200))
    r = c.get(f"{TREK_URL}/api/v1/stats", headers=bearer)
    record("v1_stats", r)
    fixture("api_v1_stats", check(r, 200))
    r = c.get(f"{TREK_URL}/api/v1/stats", headers={"Authorization": f"Bearer {narrow}"})
    record("v1_stats_narrow_key", r)

    errors = {
        "no_token": ("/api/v1/trips", {}),
        "bad_api_key": ("/api/v1/trips", {"Authorization": "Bearer trek_" + "0" * 48}),
        "bad_x_api_key": ("/api/v1/trips", {"X-API-Key": "trek_" + "0" * 48}),
        "non_trek_token": (
            "/api/v1/trips",
            {"Authorization": "Bearer not-a-trek-token"},
        ),
        "session_jwt_on_v1": (
            "/api/v1/trips",
            {"Authorization": f"Bearer {session_jwt}"},
        ),
        "basic_scheme": ("/api/v1/trips", {"Authorization": f"Basic {full}"}),
        "missing_scope": ("/api/v1/trips", {"Authorization": f"Bearer {narrow}"}),
        "missing_scope_bucket_list": (
            "/api/v1/bucket-list",
            {"Authorization": f"Bearer {narrow}"},
        ),
        "bad_include": (f"/api/v1/trips/{trips['current']}?include=budget", bearer),
        "trip_not_found": ("/api/v1/trips/999999", bearer),
        "invalid_trip_id": ("/api/v1/trips/12abc", bearer),
        "unknown_v1_path": ("/api/v1/budget", bearer),
    }
    for name, (path, headers) in errors.items():
        r = c.get(f"{TREK_URL}{path}", headers=headers)
        error_fixture(name, record(f"v1_error_{name}", r))
        log(f"v1 error {name}: {r.status} {r.text[:120]}")


def probe_rate_limit(state: dict[str, Any]) -> None:
    """Burn through the 120 requests/minute budget (per key owner); runs last."""
    narrow = state["api_keys"]["stats_only"]
    c = Client()
    statuses: dict[int, int] = {}
    last = None
    for _ in range(130):
        last = c.get(
            f"{TREK_URL}/api/v1/stats", headers={"Authorization": f"Bearer {narrow}"}
        )
        statuses[last.status] = statuses.get(last.status, 0) + 1
        if last.status == 429:
            break
    assert last is not None
    entry = record(
        "v1_rate_limit",
        last,
        body={"status_counts": statuses, "last_body": last.json()},
    )
    error_fixture("rate_limited", {**entry, "body": last.json()})
    log(f"v1 rate limit: {statuses}")


# --- OAuth


def probe_discovery() -> dict[str, Any]:
    c = Client()
    docs = {
        "oauth_metadata": "/.well-known/oauth-authorization-server",
        "oauth_protected_resource": "/.well-known/oauth-protected-resource",
        "oauth_protected_resource_mcp": "/.well-known/oauth-protected-resource/mcp",
        "oauth_metadata_under_mcp": "/mcp/.well-known/oauth-authorization-server",
        "openid_configuration": "/.well-known/openid-configuration",
    }
    out = {}
    for name, path in docs.items():
        r = c.get(f"{TREK_URL}{path}")
        record(f"discovery_{name}", r)
        log(f"{path} -> {r.status}")
        if (
            r.status == 200
            and isinstance(r.json(), dict)
            and "_non_json_body" not in r.json()
        ):
            fixture(name, r.json())
            out[name] = r.json()
    return out


def dcr(body: dict[str, Any], name: str) -> Response:
    r = Client().post(f"{TREK_URL}/oauth/register", json_body=body)
    record(f"dcr_{name}", r, request={"url": "/oauth/register", "body": body})
    log(f"DCR {name}: {r.status} {r.text[:160]}")
    return r


def probe_dcr(state: dict[str, Any]) -> dict[str, Any]:
    """Register clients; DCR is limited to 20 registrations per hour per IP."""
    base = {
        "client_name": "Home Assistant (E2E)",
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
    }
    public = dcr(
        {
            **base,
            "redirect_uris": [HA_REDIRECT_URI],
            "token_endpoint_auth_method": "none",
        },
        "public_loopback",
    )
    if public.status == 429 and state.get("dcr_public_client"):
        log(
            "DCR rate limited; reusing the client from .state.json"
            " and skipping DCR variants"
        )
        client = state["dcr_public_client"]
        SECRETS[client["client_id"]] = "<dcr-client-id>"
        return client
    client = check(public, 200, 201)
    SECRETS[client["client_id"]] = "<dcr-client-id>"
    fixture("oauth_dcr_public", client)
    state["dcr_public_client"] = client
    save_state(state)

    confidential = dcr(
        {
            **base,
            "redirect_uris": [HA_REDIRECT_URI],
            "token_endpoint_auth_method": "client_secret_post",
        },
        "confidential_loopback",
    )
    if confidential.status in (200, 201):
        SECRETS[confidential.json()["client_id"]] = "<dcr-confidential-client-id>"
        fixture("oauth_dcr_confidential", confidential.json())
    lan = dcr(
        {
            **base,
            "redirect_uris": ["http://homeassistant.local:8123/auth/external/callback"],
        },
        "http_lan",
    )
    if lan.status != 429:
        error_fixture("dcr_http_non_loopback", record("dcr_http_lan", lan))
    dcr(
        {**base, "redirect_uris": ["https://my.home-assistant.io/redirect/oauth"]},
        "my_home_assistant",
    )
    dcr(
        {**base, "redirect_uris": ["http://localhost:8123/auth/external/callback"]},
        "http_localhost",
    )
    dcr(
        {
            **base,
            "redirect_uris": [HA_REDIRECT_URI],
            "grant_types": ["client_credentials"],
        },
        "client_credentials_grant",
    )
    dcr(
        {**base, "redirect_uris": [HA_REDIRECT_URI], "scope": "trips:read budget:read"},
        "with_scope",
    )
    return client


def authorize(
    browser: Client,
    client_id: str,
    scope: str,
    *,
    name: str,
    resource: str | None = MCP_URL,
) -> dict[str, Any]:
    """Drive /oauth/authorize and the SPA consent API; return code + verifier."""
    verifier, challenge = pkce_pair()
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": HA_REDIRECT_URI,
        "scope": scope,
        "state": "probe-state-123",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if resource:
        params["resource"] = resource
    qs = urllib.parse.urlencode(params)
    r = browser.get(f"{TREK_URL}/oauth/authorize?{qs}")
    record(
        f"oauth_{name}_authorize_redirect",
        r,
        body={"status": r.status, "location": r.location},
    )
    validate = browser.get(f"{TREK_URL}/api/oauth/authorize/validate?{qs}")
    record(f"oauth_{name}_validate", validate)
    consent = browser.post(
        f"{TREK_URL}/api/oauth/authorize", json_body={**params, "approved": True}
    )
    record(
        f"oauth_{name}_consent",
        consent,
        request={"url": "/api/oauth/authorize", "body": {**params, "approved": True}},
    )
    redirect = check(consent, 200)["redirect"]
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(redirect).query)
    return {
        "code": query["code"][0],
        "state": query.get("state", [None])[0],
        "verifier": verifier,
        "validate": validate.json(),
    }


def redact_form(form: dict[str, str]) -> dict[str, str]:
    return {k: (f"<{k}>" if k in SENSITIVE_FORM_FIELDS else v) for k, v in form.items()}


def token(form: dict[str, str], name: str) -> Response:
    r = Client().post(f"{TREK_URL}/oauth/token", form=form)
    record(
        f"token_{name}", r, request={"url": "/oauth/token", "form": redact_form(form)}
    )
    log(f"token {name}: {r.status} {r.text[:140]}")
    return r


def probe_oauth(state: dict[str, Any], dcr_client: dict[str, Any]) -> dict[str, Any]:
    client_id = dcr_client["client_id"]
    tokens: dict[str, Any] = {}

    anon = Client()
    qs = urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": HA_REDIRECT_URI,
            "scope": HA_SCOPES,
            "state": "x",
            "code_challenge": pkce_pair()[1],
            "code_challenge_method": "S256",
        },
    )
    r = anon.get(f"{TREK_URL}/oauth/authorize?{qs}")
    record(
        "oauth_authorize_anonymous",
        r,
        body={"status": r.status, "location": r.location},
    )
    record(
        "oauth_validate_anonymous",
        anon.get(f"{TREK_URL}/api/oauth/authorize/validate?{qs}"),
    )
    record(
        "oauth_consent_anonymous",
        anon.post(
            f"{TREK_URL}/api/oauth/authorize",
            json_body={"client_id": client_id, "approved": True},
        ),
    )

    browser = Client()
    sso = trek_sso_login(browser)
    REPORT["sso_login"] = sanitize(
        {"hops": sso["hops"], "exchange": sso["exchange"], "me": sso["me"]}
    )
    log(f"SSO login hops: {len(sso['hops'])}")

    grant = authorize(browser, client_id, HA_SCOPES, name="first")
    fixture("oauth_authorize_validate", grant["validate"])
    r = token(
        {
            "grant_type": "authorization_code",
            "code": grant["code"],
            "redirect_uri": HA_REDIRECT_URI,
            "client_id": client_id,
            "code_verifier": grant["verifier"],
            "resource": MCP_URL,
        },
        "authorization_code",
    )
    tokens["user"] = check(r, 200)
    fixture("oauth_token_authorization_code", tokens["user"])

    replay = token(
        {
            "grant_type": "authorization_code",
            "code": grant["code"],
            "redirect_uri": HA_REDIRECT_URI,
            "client_id": client_id,
            "code_verifier": grant["verifier"],
        },
        "authorization_code_replay",
    )
    error_fixture(
        "oauth_code_replay", record("token_authorization_code_replay", replay)
    )

    # Second consent: is it still required once the client has been approved?
    again = authorize(browser, client_id, "trips:read", name="second")
    REPORT["oauth_second_validate"] = sanitize(again["validate"])
    bad_verifier = token(
        {
            "grant_type": "authorization_code",
            "code": again["code"],
            "redirect_uri": HA_REDIRECT_URI,
            "client_id": client_id,
            "code_verifier": "wrong" * 10,
        },
        "authorization_code_bad_verifier",
    )
    error_fixture(
        "oauth_bad_pkce_verifier",
        record("token_authorization_code_bad_verifier", bad_verifier),
    )

    # Without `resource` the audience defaults to the MCP endpoint.
    no_res = authorize(
        browser, client_id, "trips:read", name="no_resource", resource=None
    )
    tokens["no_resource"] = check(
        token(
            {
                "grant_type": "authorization_code",
                "code": no_res["code"],
                "redirect_uri": HA_REDIRECT_URI,
                "client_id": client_id,
                "code_verifier": no_res["verifier"],
            },
            "authorization_code_without_resource",
        ),
        200,
    )

    # Refresh rotation.
    first_refresh = tokens["user"]["refresh_token"]
    r = token(
        {
            "grant_type": "refresh_token",
            "refresh_token": first_refresh,
            "client_id": client_id,
        },
        "refresh",
    )
    tokens["refreshed"] = check(r, 200)
    fixture("oauth_token_refresh", tokens["refreshed"])
    REPORT["refresh_rotates"] = tokens["refreshed"]["refresh_token"] != first_refresh
    r = token(
        {
            "grant_type": "refresh_token",
            "refresh_token": first_refresh,
            "client_id": client_id,
        },
        "refresh_reuse_within_grace",
    )
    REPORT["refresh_reuse_within_grace_status"] = r.status
    if r.status == 200:
        tokens["refreshed"] = r.json()
    r = token(
        {
            "grant_type": "refresh_token",
            "refresh_token": "trekrf_bogus",
            "client_id": client_id,
        },
        "refresh_bogus",
    )
    error_fixture("oauth_refresh_invalid", record("token_refresh_bogus", r))

    # client_credentials with the machine client created in seed.py.
    machine = state["oauth_machine_client"]
    SECRETS[machine["client_id"]] = "<machine-client-id>"
    r = token(
        {
            "grant_type": "client_credentials",
            "client_id": machine["client_id"],
            "client_secret": machine["client_secret"],
            "scope": "trips:read budget:read",
        },
        "client_credentials",
    )
    tokens["machine"] = check(r, 200)
    fixture("oauth_token_client_credentials", tokens["machine"])
    r = token(
        {
            "grant_type": "client_credentials",
            "client_id": machine["client_id"],
            "client_secret": machine["client_secret"],
        },
        "client_credentials_no_scope",
    )
    if r.status == 200:
        tokens["machine_all"] = r.json()
    r = token(
        {
            "grant_type": "client_credentials",
            "client_id": machine["client_id"],
            "client_secret": "trekcs_wrong",
        },
        "client_credentials_bad_secret",
    )
    error_fixture(
        "oauth_client_credentials_bad_secret",
        record("token_client_credentials_bad_secret", r),
    )
    r = token(
        {"grant_type": "client_credentials", "client_id": client_id},
        "client_credentials_public_client",
    )
    error_fixture(
        "oauth_client_credentials_public_client",
        record("token_client_credentials_public_client", r),
    )

    # Userinfo and OAuth token on the REST API.
    for name, tok in (
        ("user", tokens["refreshed"]["access_token"]),
        ("machine", tokens["machine"]["access_token"]),
    ):
        r = Client().get(
            f"{TREK_URL}/oauth/userinfo", headers={"Authorization": f"Bearer {tok}"}
        )
        record(f"oauth_userinfo_{name}", r)
        if name == "user" and r.status == 200:
            fixture("oauth_userinfo", r.json())
        r = Client().get(
            f"{TREK_URL}/api/v1/trips", headers={"Authorization": f"Bearer {tok}"}
        )
        error_fixture(
            f"oauth_token_on_v1_{name}", record(f"v1_with_oauth_token_{name}", r)
        )
        r = Client().get(
            f"{TREK_URL}/api/trips", headers={"Authorization": f"Bearer {tok}"}
        )
        record(
            f"internal_api_with_oauth_token_{name}",
            r,
            body={"status": r.status, "body": r.json()},
        )

    # Sessions the user can see / revoke in TREK's settings.
    r = browser.get(f"{TREK_URL}/api/oauth/sessions")
    record("oauth_sessions", r)
    if r.status == 200:
        fixture("oauth_sessions", r.json())
    return {"tokens": tokens, "browser": browser, "client_id": client_id}


def probe_revoke(oauth: dict[str, Any]) -> None:
    tok = oauth["tokens"]["no_resource"]
    r = Client().post(
        f"{TREK_URL}/oauth/revoke",
        form={"token": tok["refresh_token"], "client_id": oauth["client_id"]},
    )
    record("oauth_revoke_refresh", r, body={"status": r.status, "body": r.json()})
    r = token(
        {
            "grant_type": "refresh_token",
            "refresh_token": tok["refresh_token"],
            "client_id": oauth["client_id"],
        },
        "refresh_after_revoke",
    )
    access_after = mcp_initialize(tok["access_token"], record_as=None)
    REPORT["access_token_after_refresh_revoke"] = {
        "mcp_initialize_status": access_after["status"]
    }


def wait_grace(oauth: dict[str, Any]) -> None:
    log("waiting 31s to test refresh reuse after the 30s rotation grace period")
    original = oauth["tokens"]["user"]["refresh_token"]
    time.sleep(31)
    r = token(
        {
            "grant_type": "refresh_token",
            "refresh_token": original,
            "client_id": oauth["client_id"],
        },
        "refresh_reuse_after_grace",
    )
    error_fixture(
        "oauth_refresh_reuse_after_grace", record("token_refresh_reuse_after_grace", r)
    )
    current = oauth["tokens"]["refreshed"]
    r = Client().post(
        MCP_URL,
        json_body=rpc("initialize", init_params(), 1),
        headers=mcp_headers(current["access_token"]),
    )
    REPORT["family_after_reuse_detection"] = {
        "mcp_status_with_latest_access_token": r.status
    }
    r = token(
        {
            "grant_type": "refresh_token",
            "refresh_token": current["refresh_token"],
            "client_id": oauth["client_id"],
        },
        "refresh_latest_after_reuse",
    )
    REPORT["family_after_reuse_detection"]["latest_refresh_status"] = r.status


# --- MCP


def rpc(
    method: str, params: dict[str, Any] | None = None, rid: int | None = None
) -> dict[str, Any]:
    msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        msg["params"] = params
    if rid is not None:
        msg["id"] = rid
    return msg


def init_params() -> dict[str, Any]:
    return {
        "protocolVersion": MCP_PROTOCOL_VERSION,
        "capabilities": {},
        "clientInfo": {"name": "home-assistant-trek-e2e", "version": "0.0.0"},
    }


def mcp_headers(access_token: str, session: str | None = None) -> dict[str, str]:
    h = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
    }
    if session:
        h["Mcp-Session-Id"] = session
    return h


def parse_mcp(resp: Response) -> Any:
    if resp.headers.get("content-type", "").startswith("text/event-stream"):
        messages = []
        for block in resp.text.split("\n\n"):
            data = "\n".join(
                line[5:].lstrip()
                for line in block.splitlines()
                if line.startswith("data:")
            )
            if data:
                messages.append(json.loads(data))
        return messages[-1] if len(messages) == 1 else messages
    return resp.json()


def mcp_initialize(
    access_token: str, record_as: str | None = "mcp_initialize"
) -> dict[str, Any]:
    r = Client().post(
        MCP_URL,
        json_body=rpc("initialize", init_params(), 1),
        headers=mcp_headers(access_token),
    )
    out = {
        "status": r.status,
        "session": r.headers.get("mcp-session-id"),
        "content_type": r.headers.get("content-type"),
    }
    if record_as:
        body = parse_mcp(r) if r.status == 200 else r.json()
        record(
            record_as,
            r,
            body={
                "raw_sse": r.text[:2000]
                if "event-stream" in out["content_type"]
                else None,
                "parsed": body,
            },
        )
        out["body"] = body
    if out["session"]:
        SECRETS[out["session"]] = "<mcp-session-id>"
        Client().post(
            MCP_URL,
            json_body=rpc("notifications/initialized"),
            headers=mcp_headers(access_token, out["session"]),
        )
    return out


def mcp_call(
    access_token: str,
    session: str,
    method: str,
    params: dict[str, Any] | None,
    rid: int,
) -> tuple[Response, Any]:
    r = Client().post(
        MCP_URL,
        json_body=rpc(method, params, rid),
        headers=mcp_headers(access_token, session),
    )
    return r, (parse_mcp(r) if r.status == 200 else r.json())


def tool_args(tool: dict[str, Any], trip_id: int) -> dict[str, Any] | None:
    schema = tool.get("inputSchema") or {}
    required = set(schema.get("required") or [])
    props = schema.get("properties") or {}
    args: dict[str, Any] = {}
    for name in required:
        if name in ("tripId", "trip_id"):
            args[name] = trip_id
        else:
            return None
    for name in ("tripId", "trip_id"):
        if (
            name in props
            and name not in args
            and tool["name"].startswith(("list_", "get_"))
        ):
            args[name] = trip_id
    return args


def probe_mcp(oauth: dict[str, Any], state: dict[str, Any], session_jwt: str) -> None:
    access = oauth["tokens"]["refreshed"]["access_token"]
    trip_id = state["trips"]["current"]

    r = Client().post(
        MCP_URL,
        json_body=rpc("initialize", init_params(), 1),
        headers={"Accept": "application/json, text/event-stream"},
    )
    error_fixture("mcp_no_token", record("mcp_no_token", r))
    r = Client().post(
        MCP_URL,
        json_body=rpc("initialize", init_params(), 1),
        headers=mcp_headers(state["api_keys"]["full"]),
    )
    error_fixture("mcp_rest_api_key", record("mcp_with_rest_api_key", r))
    r = Client().post(
        MCP_URL, json_body=rpc("tools/list", {}, 2), headers=mcp_headers(access)
    )
    error_fixture("mcp_no_session", record("mcp_without_session", r))
    r = Client().post(
        MCP_URL,
        json_body=rpc("tools/list", {}, 2),
        headers=mcp_headers(access, "00000000-0000-0000-0000-000000000000"),
    )
    error_fixture("mcp_unknown_session", record("mcp_unknown_session", r))
    r = Client().post(
        MCP_URL,
        json_body=rpc("initialize", init_params(), 1),
        headers={**mcp_headers(access), "Accept": "application/json"},
    )
    record(
        "mcp_initialize_json_only_accept",
        r,
        body={"status": r.status, "body": r.json()},
    )

    init = mcp_initialize(access)
    fixture("mcp_initialize", init["body"])
    session = init["session"]
    log(
        f"MCP initialize: {init['status']} content-type={init['content_type']}"
        f" session={'yes' if session else 'no'}"
    )
    REPORT["mcp_session"] = {
        "status": init["status"],
        "content_type": init["content_type"],
        "has_session_id": bool(session),
    }

    tools: list[dict[str, Any]] = []
    cursor = None
    rid = 10
    while True:
        r, body = mcp_call(
            access, session, "tools/list", {"cursor": cursor} if cursor else {}, rid
        )
        rid += 1
        result = body.get("result", {})
        tools.extend(result.get("tools", []))
        cursor = result.get("nextCursor")
        if not cursor:
            break
    record(
        "mcp_tools_list",
        r,
        body={"count": len(tools), "names": sorted(t["name"] for t in tools)},
    )
    fixture("mcp_tools_list", {"tools": tools})
    log(f"MCP tools/list (OAuth read scopes): {len(tools)} tools")

    for method in ("resources/list", "resources/templates/list", "prompts/list"):
        r, body = mcp_call(access, session, method, {}, rid)
        rid += 1
        record(f"mcp_{method.replace('/', '_')}", r, body=body)
        fixture(f"mcp_{method.replace('/', '_')}", body)

    r, body = mcp_call(
        access, session, "resources/read", {"uri": f"trek://trips/{trip_id}"}, rid
    )
    rid += 1
    record("mcp_resources_read_trip", r, body=body)

    called = {}
    for tool in sorted(tools, key=lambda t: t["name"]):
        name = tool["name"]
        if any(h in name for h in EXTERNAL_TOOL_HINTS):
            continue
        args = tool_args(tool, trip_id)
        if args is None or not name.startswith(("list_", "get_")):
            continue
        r, body = mcp_call(
            access, session, "tools/call", {"name": name, "arguments": args}, rid
        )
        rid += 1
        result = body.get("result", body)
        called[name] = {
            "status": r.status,
            "args": args,
            "isError": result.get("isError"),
        }
        payload = {"arguments": args, "result": result}
        if name in FIXTURE_TOOLS:
            fixture(f"mcp_{name}", payload)
        else:
            extra = HERE / ".artifacts" / "mcp"
            extra.mkdir(parents=True, exist_ok=True)
            (extra / f"{name}.json").write_text(
                json.dumps(sanitize(payload), indent=2, ensure_ascii=False) + "\n"
            )
    REPORT["mcp_tool_calls"] = called
    log(f"MCP called {len(called)} read tools: {sorted(called)}")

    r, body = mcp_call(
        access,
        session,
        "tools/call",
        {"name": "create_trip", "arguments": {"title": "nope"}},
        rid,
    )
    record("mcp_write_tool_with_read_scope", r, body=body)

    # Machine token (client_credentials) and the TREK session JWT.
    m = mcp_initialize(
        oauth["tokens"]["machine"]["access_token"], record_as="mcp_initialize_machine"
    )
    if m["session"]:
        r, body = mcp_call(
            oauth["tokens"]["machine"]["access_token"],
            m["session"],
            "tools/list",
            {},
            1,
        )
        names = sorted(t["name"] for t in body.get("result", {}).get("tools", []))
        REPORT["mcp_machine_tools"] = names
        r, body = mcp_call(
            oauth["tokens"]["machine"]["access_token"],
            m["session"],
            "tools/call",
            {"name": "list_trips", "arguments": {}},
            2,
        )
        record("mcp_machine_list_trips", r, body=body)
    j = mcp_initialize(session_jwt, record_as="mcp_initialize_session_jwt")
    if j["session"]:
        r, body = mcp_call(session_jwt, j["session"], "tools/list", {}, 1)
        REPORT["mcp_session_jwt_tool_count"] = len(
            body.get("result", {}).get("tools", [])
        )
        full_tools = body.get("result", {}).get("tools", [])
        # The full schema dump is ~1.4 MB, so only the names become a fixture.
        fixture(
            "mcp_tools_list_full_access_names",
            {"tools": sorted(t["name"] for t in full_tools)},
        )
        (HERE / ".artifacts").mkdir(exist_ok=True)
        (HERE / ".artifacts" / "mcp_tools_list_full_access.json").write_text(
            json.dumps(sanitize({"tools": full_tools}), indent=2, ensure_ascii=False)
            + "\n",
        )

    # Session reuse across tokens and teardown.
    r, _ = mcp_call(
        oauth["tokens"]["machine"]["access_token"], session, "tools/list", {}, 99
    )
    record("mcp_session_other_client", r)
    r = Client().delete(MCP_URL, headers=mcp_headers(access, session))
    record("mcp_delete_session", r, body={"status": r.status, "text": r.text[:300]})
    r, _ = mcp_call(access, session, "tools/list", {}, 100)
    record("mcp_after_delete", r)


# --- main


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="skip the refresh-token grace period check",
    )
    args = parser.parse_args()

    state = load_state()
    if not state.get("api_keys"):
        print("run seed.py first", file=sys.stderr)
        return 1
    machine = state["oauth_machine_client"]
    SECRETS.update(
        {
            machine["client_secret"]: "trekcs_<redacted-client-secret>",
            state["api_keys"]["full"]: "trek_<redacted-api-key>",
            state["api_keys"]["stats_only"]: "trek_<redacted-api-key>",
            state["pocket_id"]["user_id"]: "<pocket-id-user-id>",
        },
    )

    admin = Client()
    sessions = state.get("sessions", {})
    admin.cookies["127.0.0.1"] = {"trek_session": sessions.get("admin", "")}
    if admin.get(f"{TREK_URL}/api/auth/me").status != 200:
        admin.cookies.clear()
        trek_login(admin)
    session_jwt = admin.cookies["127.0.0.1"]["trek_session"]

    probe_rest(state, session_jwt)
    probe_discovery()
    dcr_client = probe_dcr(state)
    oauth = probe_oauth(state, dcr_client)
    probe_mcp(oauth, state, session_jwt)
    probe_revoke(oauth)
    if not args.no_wait:
        wait_grace(oauth)
    probe_rate_limit(state)

    out = HERE / ".artifacts" / "probe-report.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(sanitize(REPORT), indent=2, ensure_ascii=False) + "\n")
    log(
        f"wrote {out.relative_to(HERE.parent.parent)} and fixtures in"
        f" {FIXTURES_DIR.relative_to(HERE.parent.parent)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
