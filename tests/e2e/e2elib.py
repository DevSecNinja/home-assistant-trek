"""Tiny stdlib HTTP helpers shared by seed.py and probe.py.

Deliberately dependency-free: no redirects are followed automatically (OAuth
flows need to see every hop) and cookies are kept per hostname while ignoring
the ``Secure`` flag, because TREK runs on plain-HTTP loopback. Pocket ID uses
HTTPS with the throwaway CA from ``gen-certs.sh``.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import http.cookies
import json
import os
import secrets
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
STATE_FILE = HERE / ".state.json"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "trek"

TREK_URL = "http://127.0.0.1:13000"
POCKET_ID_URL = "https://localhost:11411"
CA_FILE = HERE / "certs" / "ca.pem"
# The card tests run a second Home Assistant on another port (run.sh cards-up).
HA_URL = os.environ.get("HATREK_E2E_HA_URL", "http://127.0.0.1:18123")
# Home Assistant's time zone, from config/configuration.yaml (test_ha_ready
# checks it). The integration counts trip days by HA's local date, so seeded
# trip dates and expected values use that date too, not the host's.
HA_TZ = ZoneInfo("Europe/Amsterdam")

# Throwaway credentials, mirrored from compose.yaml.
TREK_ADMIN_EMAIL = "admin@hatrek.test"
TREK_ADMIN_PASSWORD = "HaTrek-E2E-admin-pw-1"
POCKET_ID_STATIC_API_KEY = "hatrek-e2e-test-only-pocket-id-static-api-key"
OIDC_CLIENT_ID = "hatrek-e2e-trek"
OIDC_CLIENT_SECRET = "hatrek-e2e-test-only-oidc-client-secret"
SSO_USERNAME = "ssouser"
SSO_EMAIL = "sso.user@hatrek.test"


def ha_today() -> dt.date:
    """Today's date in Home Assistant's time zone."""
    return dt.datetime.now(HA_TZ).date()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if CA_FILE.exists():
        ctx.load_verify_locations(CA_FILE)
    return ctx


_OPENER = urllib.request.build_opener(
    _NoRedirect, urllib.request.HTTPSHandler(context=_ssl_context())
)


@dataclass
class Response:
    status: int
    headers: dict[str, str]
    raw_headers: list[tuple[str, str]]
    body: bytes
    url: str

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    def json(self) -> Any:
        if not self.body:
            return None
        try:
            return json.loads(self.body)
        except ValueError:
            return {"_non_json_body": self.text[:2000]}

    @property
    def location(self) -> str | None:
        loc = self.headers.get("location")
        return urllib.parse.urljoin(self.url, loc) if loc else None


@dataclass
class Client:
    """A cookie-keeping HTTP client (one "browser")."""

    cookies: dict[str, dict[str, str]] = field(default_factory=dict)
    default_headers: dict[str, str] = field(default_factory=dict)

    def cookie_header(self, host: str) -> str | None:
        jar = self.cookies.get(host) or {}
        return "; ".join(f"{k}={v}" for k, v in jar.items()) or None

    def request(
        self,
        method: str,
        url: str,
        *,
        json_body: Any = None,
        form: dict[str, str] | None = None,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        cookies: bool = True,
        timeout: float = 30,
    ) -> Response:
        hdrs = {
            "Accept": "application/json, */*",
            **self.default_headers,
            **(headers or {}),
        }
        if json_body is not None:
            data = json.dumps(json_body).encode()
            hdrs.setdefault("Content-Type", "application/json")
        elif form is not None:
            data = urllib.parse.urlencode(form).encode()
            hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
        host = urllib.parse.urlsplit(url).hostname or ""
        if cookies and (ch := self.cookie_header(host)):
            hdrs["Cookie"] = ch
        req = urllib.request.Request(url, data=data, method=method, headers=hdrs)  # noqa: S310
        try:
            resp = _OPENER.open(req, timeout=timeout)
        except urllib.error.HTTPError as err:
            resp = err
        body = resp.read()
        raw = list(resp.headers.items())
        if cookies:
            for k, v in raw:
                if k.lower() == "set-cookie":
                    self._store_cookie(host, v)
        return Response(
            status=resp.status if hasattr(resp, "status") else resp.code,
            headers={k.lower(): v for k, v in raw},
            raw_headers=raw,
            body=body,
            url=url,
        )

    def _store_cookie(self, host: str, header: str) -> None:
        c: http.cookies.SimpleCookie = http.cookies.SimpleCookie()
        try:
            c.load(header)
        except http.cookies.CookieError:
            name, _, rest = header.partition("=")
            self.cookies.setdefault(host, {})[name.strip()] = rest.split(";", 1)[0]
            return
        for name, morsel in c.items():
            jar = self.cookies.setdefault(host, {})
            expired = morsel["max-age"] == "0" or (
                morsel["expires"] and "1970" in morsel["expires"]
            )
            if expired or morsel.value == "":
                jar.pop(name, None)
            else:
                jar[name] = morsel.value

    def get(self, url: str, **kw: Any) -> Response:
        return self.request("GET", url, **kw)

    def post(self, url: str, **kw: Any) -> Response:
        return self.request("POST", url, **kw)

    def put(self, url: str, **kw: Any) -> Response:
        return self.request("PUT", url, **kw)

    def delete(self, url: str, **kw: Any) -> Response:
        return self.request("DELETE", url, **kw)


def check(resp: Response, *ok: int) -> Any:
    if resp.status not in (ok or (200, 201)):
        raise RuntimeError(f"{resp.url} -> HTTP {resp.status}: {resp.text[:800]}")
    return resp.json()


def pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )
    return verifier, challenge


def load_state() -> dict[str, Any]:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {}


def save_state(state: dict[str, Any]) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    STATE_FILE.chmod(0o600)


def trek_login(
    client: Client, email: str = TREK_ADMIN_EMAIL, password: str = TREK_ADMIN_PASSWORD
) -> Any:
    return check(
        client.post(
            f"{TREK_URL}/api/auth/login",
            json_body={"email": email, "password": password},
        ),
        200,
    )


def pocket_id_admin() -> Client:
    return Client(default_headers={"X-API-Key": POCKET_ID_STATIC_API_KEY})


def pocket_id_user_id(admin: Client, username: str = SSO_USERNAME) -> str:
    users = check(admin.get(f"{POCKET_ID_URL}/api/admin/users?search={username}"), 200)[
        "data"
    ]
    return next(u["id"] for u in users if u["username"] == username)


def follow(
    client: Client, resp: Response, *, limit: int = 10
) -> tuple[Response, list[str]]:
    """Follow redirects by hand, returning the final response and every hop."""
    hops = []
    while resp.status in (301, 302, 303, 307, 308) and resp.location and limit > 0:
        hops.append(resp.location)
        if not resp.location.startswith(("http://", "https://")):
            break
        resp = client.get(resp.location)
        limit -= 1
    return resp, hops


def trek_sso_login(client: Client, username: str = SSO_USERNAME) -> dict[str, Any]:
    """Log ``client`` in to TREK through Pocket ID without a passkey.

    Pocket ID's admin API mints a one-time access token, which the "browser"
    redeems for a Pocket ID session. TREK's /api/auth/oidc/login then bounces
    through Pocket ID (consent skipped) back to TREK's callback, which redirects
    to ``/login?oidc_code=...``; the SPA would then call /api/auth/oidc/exchange.
    """
    admin = pocket_id_admin()
    uid = pocket_id_user_id(admin, username)
    ott = check(
        admin.post(
            f"{POCKET_ID_URL}/api/admin/users/{uid}/one-time-access-token",
            json_body={"ttl": "15m"},
        ),
        200,
        201,
    )["token"]
    check(
        client.post(
            f"{POCKET_ID_URL}/api/one-time-access-token", json_body={"token": ott}
        ),
        200,
    )
    final, hops = follow(client, client.get(f"{TREK_URL}/api/auth/oidc/login"))
    landing = next(
        (h for h in hops if "oidc_code=" in h or "oidc_error=" in h),
        hops[-1] if hops else "",
    )
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(landing).query)
    if "oidc_code" not in query:
        raise RuntimeError(
            f"SSO login did not yield an oidc_code: hops={hops} final={final.status}"
        )
    result = check(
        client.get(f"{TREK_URL}/api/auth/oidc/exchange?code={query['oidc_code'][0]}"),
        200,
    )
    return {
        "hops": hops,
        "exchange": result,
        "me": check(client.get(f"{TREK_URL}/api/auth/me"), 200),
    }
