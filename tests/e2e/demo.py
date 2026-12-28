"""Prepare the running stack for a hands-on browser demo.

Run through ``run.sh demo`` after ``run.sh up``: it onboards a fresh Home
Assistant, installs the built-in card dashboard from docs/dashboard.md (its cards
fill in once the TREK entry for the SSO user exists) and prints the logins,
including a Pocket ID one-time login link for the SSO user. No TREK entry is
added, so every sign-in method can be tried by hand.
"""

from __future__ import annotations

import re
import sys

import yaml
from e2elib import (
    POCKET_ID_URL,
    REPO_ROOT,
    TREK_ADMIN_EMAIL,
    TREK_ADMIN_PASSWORD,
    TREK_URL,
    check,
    load_state,
    pocket_id_admin,
    pocket_id_user_id,
    save_state,
)
from hae2e import HA_OWNER, HA_URL, HomeAssistant

DASHBOARD = "trek-travel"
LINK_TTL = "1h"


def dashboard_config() -> dict:
    text = (REPO_ROOT / "docs" / "dashboard.md").read_text()
    match = re.search(r"<!-- demo-dashboard -->\s*```yaml\n(.*?)```", text, re.DOTALL)
    if not match:
        sys.exit("docs/dashboard.md has no demo-dashboard yaml block")
    return yaml.safe_load(match.group(1))


def install_dashboard(ha: HomeAssistant) -> None:
    existing = ha.ws({"type": "lovelace/dashboards/list"})
    if not any(d["url_path"] == DASHBOARD for d in existing):
        ha.ws(
            {
                "type": "lovelace/dashboards/create",
                "url_path": DASHBOARD,
                "title": "Travel",
                "icon": "mdi:airplane",
                "show_in_sidebar": True,
                "require_admin": False,
                "mode": "storage",
            }
        )
    ha.ws(
        {
            "type": "lovelace/config/save",
            "url_path": DASHBOARD,
            "config": dashboard_config(),
        }
    )


def login_link() -> str:
    admin = pocket_id_admin()
    uid = pocket_id_user_id(admin)
    token = check(
        admin.post(
            f"{POCKET_ID_URL}/api/admin/users/{uid}/one-time-access-token",
            json_body={"ttl": LINK_TTL},
        ),
        200,
        201,
    )["token"]
    return f"{POCKET_ID_URL}/lc/{token}"


def main() -> int:
    state = load_state()
    ha = HomeAssistant.connect(state)
    save_state(state)
    install_dashboard(ha)
    link = "" if "--no-link" in sys.argv else login_link()
    print(f"""
Home Assistant  {HA_URL}
    login       {HA_OWNER["username"]} / {HA_OWNER["password"]}
    dashboard   {HA_URL}/{DASHBOARD}
TREK            {TREK_URL}
    admin       {TREK_ADMIN_EMAIL} / {TREK_ADMIN_PASSWORD}
    API key     {state["api_keys"]["full"]}  (SSO user, all scopes)
    machine     {state["oauth_admin_machine_client"]["client_id"]}
                / {state["oauth_admin_machine_client"]["client_secret"]}  (admin)
Pocket ID       {POCKET_ID_URL}
    SSO user    {state["pocket_id"]["username"]} (no passkey); one-time login link,
                valid {LINK_TTL}: {link or "(skipped)"}
""")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
