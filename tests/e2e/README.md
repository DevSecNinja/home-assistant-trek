# TREK end-to-end environment

A throwaway local stack for checking how TREK actually behaves, and for
running the integration in a real Home Assistant against it
([`test_e2e.py`](test_e2e.py), [`test_blueprints_e2e.py`](test_blueprints_e2e.py)).

| Service        | Container                  | URL (host and containers) | Image                                             |
| -------------- | -------------------------- | ------------------------- | ------------------------------------------------- |
| TREK           | `hatrek-e2e-trek`          | `http://127.0.0.1:13000`  | `mauriceboe/trek:5.3.1`                           |
| Pocket ID      | `hatrek-e2e-pocket-id`     | `https://localhost:11411` | `ghcr.io/pocket-id/pocket-id:v3.5.0`              |
| Home Assistant | `hatrek-e2e-homeassistant` | `http://127.0.0.1:18123`  | `ghcr.io/home-assistant/home-assistant:2026.12.3` |

All images are pinned by digest in [`compose.yaml`](compose.yaml). Ports are
published on `127.0.0.1` only, the volumes (`hatrek-e2e-*`) are disposable and
every credential is a test-only value.

The [E2E workflow](../../.github/workflows/e2e.yml) runs `run.sh up` and
`run.sh cards` on every pull request that touches the integration, the cards, these
tests or the Python dependencies, so Renovate's image bumps are tested before
they automerge. `test_e2e.py` reads the expected TREK version from the image tag
in `compose.yaml`. Before that, it starts `run.sh pull` to pull the images of
both stacks in the background while the toolchains install, and after a failure
`run.sh logs` writes the container logs to `.artifacts/logs` for the uploaded
artifact.

## Networking

Pocket ID and Home Assistant use `network_mode: service:trek`, so all three
share one network namespace and one loopback. The `trek` container publishes
all three ports. Each URL above is therefore the same from the host and from
inside every container, which keeps OAuth issuers and redirect URIs consistent.

- TREK accepts a plain `http://` OAuth issuer only on `localhost`/`127.0.0.1`,
  and allows plain-HTTP redirect URIs only on loopback.
- TREK runs with `NODE_ENV=production` and refuses a non-HTTPS OIDC issuer. Pocket
  ID therefore serves TLS with a certificate from [`gen-certs.sh`](gen-certs.sh),
  and TREK trusts that CA through `NODE_EXTRA_CA_CERTS`. The scripts use
  `certs/ca.pem` too.
- Pocket ID is on `localhost` and TREK on `127.0.0.1` so their cookies don't
  collide.
- Never restart `trek` on its own. The other containers keep the old, dead
  namespace (Pocket ID then fails with TLS EOF errors). Recreate the stack
  instead: `docker compose up -d --wait --force-recreate`.

## Running

Everything runs from this directory and needs Docker, `openssl` and Python 3.13
or newer. `seed.py` and `probe.py` use only the standard library; the tests
need the repository's `.venv` (`mise run install`).

```sh
./run.sh            # = ./run.sh up; or `mise run e2e` from the repository root
./run.sh test -k oauth -x   # rerun the tests against the running stack
./run.sh reset-ha   # restart Home Assistant from an empty config
./run.sh demo       # reset-ha, then set Home Assistant up for a browser demo
./run.sh probe      # re-record ../fixtures/trek/*.json
./run.sh down       # remove containers, volumes, HA state and .state.json
./run.sh cards-up   # second Home Assistant for the card tests (see below)
```

`run.sh up` runs `gen-certs.sh` (once; writes `./certs`, gitignored),
`docker compose up -d --wait` (all three services), `seed.py` and the tests.
The stack keeps running afterwards unless `E2E_TEARDOWN=1` is set. Extra
arguments after `up` or `test` go to pytest. The steps by hand:

```sh
./gen-certs.sh
docker compose up -d --wait
python3 seed.py     # idempotent; --reset recreates the trips
python3 probe.py    # optional: writes ../fixtures/trek/*.json
```

Home Assistant mounts [`config/`](config) as `/config` and
`../../custom_components/trek` read-only. Its runtime files (`.storage`, logs)
land in `config/` and are gitignored. After changing the integration, restart
Home Assistant alone with `docker compose restart homeassistant`, or use
`./run.sh reset-ha` to also wipe its state (the tests onboard it again).
Home Assistant runs as root, so with rootful Docker those files are root-owned:
`run.sh` deletes them, and the token rotation test edits them, from a throwaway
container of the same image rather than from the host.

`probe.py` takes about two minutes because it waits out the 30 second refresh
grace window. `--no-wait` skips that check. It ends by sending requests until
`/api/v1` returns 429, which locks the SSO user out of `/api/v1` for a minute.

### Trying it in a browser

`./run.sh demo` prepares the running stack for hands-on testing. It resets Home
Assistant, onboards it, installs the example dashboard from
[`docs/dashboard.md`](../../docs/dashboard.md) as `trek-travel` and prints the
logins, including a one-hour Pocket ID one-time login link for the SSO user. No
TREK entry is added, so every sign-in method can be tried by hand. The OAuth
redirect only works when Home Assistant is opened as `http://127.0.0.1:18123`.

From another machine, forward the three ports over SSH and open the printed
URLs locally:

```sh
ssh -N -L 18123:127.0.0.1:18123 -L 13000:127.0.0.1:13000 \
    -L 11411:127.0.0.1:11411 <user>@<docker-host>
```

Pocket ID uses the self-signed CA from `./certs`, so the browser shows a
certificate warning for `https://localhost:11411`.

### Seeded data

`seed.py` logs in as the bootstrap admin (`admin@hatrek.test` /
`HaTrek-E2E-admin-pw-1`) and enables the `mcp`, `packing`, `budget`, `atlas` and
`collab` addons. It then:

- creates Pocket ID user `ssouser` and OIDC client `hatrek-e2e-trek`, and signs in
  to TREK through SSO, which auto-registers TREK user `SsoUser`;
- as that user, creates three trips: Lisbon (current, today -2 to +3, EUR), Japan
  (in 40 days, JPY) and Rome (75 days ago), with "today" taken in Home
  Assistant's time zone (`Europe/Amsterdam`), not the host's, as the
  integration counts days that way. They have days, places, notes, an
  accommodation, flights, restaurant and train bookings, an unscheduled event,
  budget items in EUR/USD/JPY, packing items (some checked), todos and the admin
  as a Lisbon member;
- adds three bucket-list items;
- has the admin invite the SSO user to a throwaway trip and delete it again,
  which leaves the SSO user at least two unread in-app notifications;
- creates REST API keys `hatrek-e2e full` (all nine scopes) and
  `hatrek-e2e stats-only`;
- creates OAuth machine client `hatrek-e2e machine` (client_credentials, read
  scopes) for the SSO user, and `hatrek-e2e admin machine` for the admin.

### `.state.json`

Secrets go to `tests/e2e/.state.json` (mode 600, gitignored):

| Key                          | Contents                                                   |
| ---------------------------- | ---------------------------------------------------------- |
| `trek`                       | base URL, `admin` and `sso_user` details                   |
| `pocket_id`                  | URL, user id, username, email, OIDC client id              |
| `api_keys`                   | `full` and `stats_only` REST keys, `full_scopes`           |
| `oauth_machine_client`       | `id`, `client_id`, `client_secret`, `scopes`               |
| `oauth_admin_machine_client` | the same for the admin's machine client                    |
| `dcr_public_client`          | public client registered by `probe.py` (reused on DCR 429) |
| `trips`                      | `current`, `upcoming`, `past` trip ids                     |
| `sessions`                   | cached `trek_session` cookies (`admin`, `sso_user`)        |
| `ha_redirect_uri`            | `http://127.0.0.1:18123/auth/external/callback`            |
| `seeded_on`                  | date the trips were seeded for                             |
| `unread_notifications`       | unread in-app notifications seeded for the SSO user        |
| `home_assistant`             | HA URL, owner credentials and long-lived token (tests)     |

Trip dates are relative to `seeded_on`. `seed.py` recreates the trips when it
runs on a later day, and the tests refuse to run against a stale seed.

### Fixtures

`probe.py` writes sanitized responses to [`../fixtures/trek`](../fixtures/trek).
Tokens, secrets, client ids, codes and session ids become placeholders such as
`trek_<redacted-api-key>` or `trekoa_<redacted-access-token>`. Successful REST
and OAuth fixtures hold the response body, `error_*` fixtures hold
`{"status", "headers", "body"}` and `mcp_<tool>` fixtures hold
`{"arguments", "result"}` with the tool output still a JSON string.
The full transcript, including tool results not kept as fixtures, is in
`.artifacts/` (gitignored).

### Home Assistant tests

[`test_e2e.py`](test_e2e.py) (marker `e2e`, helpers in [`hae2e.py`](hae2e.py))
drives the real Home Assistant over its REST and websocket APIs the way the
frontend does. It onboards an owner on first use (`e2e-owner` /
`HaTrek-E2E-ha-pw-1`) and removes leftover TREK entries before starting. The
tests run in file order and share state:

1. Home Assistant is ready: time zone, no `my`, the `trek` flow handler exists.
2. API key entry: `invalid_auth` for a bogus key, `missing_scope` for the
   stats-only key, then the entry. Checks the core sensors, binary sensor and
   calendar events against the seed and `/api/v1`, no OAuth-only entities,
   that Cities visited and Places visited are registered but disabled by
   default, and `already_configured` for a duplicate.
3. Client credentials entry: `invalid_auth` for a wrong secret, then the core
   entities. The entry is removed again because it shares its unique ID
   (`<url>#<user id>`) with the OAuth entry.
4. OAuth entry: follows the external step to TREK, signs in through Pocket ID
   SSO, approves the consent screen and calls Home Assistant's
   `/auth/external/callback`. Checks that Cities visited, Places visited and
   Unread notifications start disabled, enables them through the entity
   registry and waits for Home Assistant to reload the entry (about 30 s).
   Then checks the core and OAuth-only entities: budget against MCP
   `list_budget_items`, packing progress, open to-dos, unread notifications
   and both to-do lists via `todo.get_items`. Later tests keep checking the
   enabled sensors of this entry.
5. A client credentials entry for the admin's machine client loads next to the
   OAuth entry (different unique ID) and stays configured from here on.
6. Unticked scope: reconfigures the OAuth entry with "Sign in again", expects
   TREK to require consent (a new client), and unticks `reservations:read` on
   the consent screen. Expects the
   `missing_scopes_oauth` step naming the scope, continues,
   then checks the narrowed token, the new client ID, that the old refresh
   token is revoked, that the next booking sensors are no longer
   provided, the fixable `missing_scopes_<entry id>` repair issue and the
   missing scope in diagnostics. Signing in again with every scope brings the
   sensors back and removes the issue.
7. Reauthentication: revokes the stored tokens at `/oauth/revoke`, refreshes an
   entity and expects a reauth flow, completes it through OAuth again and checks
   the entry recovers with a new refresh token and the same client.
8. Token rotation across restarts (SC-006), three times: stop Home Assistant,
   set the OAuth entry's `token.expires_at` in the past in
   `config/.storage/core.config_entries`, start it again. All entities must
   come back correct, the refresh token must have rotated, no reauth flow may
   appear, and the admin's entry must load too.
9. Outage recovery (SC-005): `docker pause hatrek-e2e-trek` (stopping it would
   take the shared network namespace down), refresh, and expect every entity
   of every entry to become unavailable without a reauth flow. After
   `docker unpause` all entities recover with correct values.
10. Diagnostics of every entry contain data, report `client.server_version`
    `5.3.1`, and include none of the secrets from `.state.json`, Home Assistant
    or the stored tokens.

[`test_blueprints_e2e.py`](test_blueprints_e2e.py) runs first (pytest takes
files in alphabetical order) and covers the flight reminder blueprints in
about a minute. It adds its own API key entry and removes it again.

1. The integration copies the three blueprints to
   `config/blueprints/automation/trek/` (byte for byte) and Home Assistant
   lists them with `blueprint/list`, next to its own examples. A deleted
   blueprint is back after a restart of Home Assistant.
2. It registers a fake Companion app through
   `POST /api/mobile_app/registrations` with
   `app_data: {"push_websocket_channel": true}` and opens its local push
   channel (`mobile_app/push_notification_channel`), as the app does. In TREK
   it books a confirmed flight, a cancelled flight and a train on the current
   trip, all departing in about four minutes, and refreshes the calendar.
3. It creates an automation from each blueprint through the automation editor
   API (`/api/config/automation/config/<id>`), with an offset that fires about
   40 seconds later and a link for the departure reminder. It expects exactly
   one notification per blueprint, for the confirmed flight, with the default
   title and message and `data` holding `url` and `clickAction` only when a
   link is set. The automation traces show that the other two bookings were
   stopped by the condition. The automations, the phone and the bookings are
   removed afterwards.

For this, `config/configuration.yaml` loads `automation` (with
`automations.yaml`, which `run.sh` creates because Home Assistant refuses to
load a config that includes a missing file) and `mobile_app`.

The pytest command in `run.sh` overrides the offline suite's settings:
`-o addopts=` drops `-m 'not e2e'`, `--disable-socket` and coverage;
`-p no:homeassistant` and `--confcutdir=tests/e2e` keep the in-process Home
Assistant test harness and `tests/conftest.py` out; `--force-enable-socket`
allows network access. Calendar responses and diagnostics are saved to
`.artifacts/ha/`, and the Home Assistant log is `config/home-assistant.log`.

### Card tests

The Lovelace cards are tested against a second Home Assistant so the main one
(and whatever you are doing in it) is left alone.
[`compose.cards.yaml`](compose.cards.yaml) (project `hatrek-e2e-cards`) runs
the same pinned image on port 18124 in TREK's network namespace with its own
config in `config-cards/` (gitignored), and the integration mounted read-only.

```sh
./run.sh cards-up     # needs a running, seeded stack (./run.sh up)
./run.sh cards-test   # Playwright; extra arguments go to `playwright test`
./run.sh cards-down   # remove only the card Home Assistant and its state
./run.sh cards        # cards-up, then cards-test (what CI runs)
```

`cards-up` writes `config-cards/configuration.yaml` from
`config/configuration.yaml`, starts the container, then runs
[`cards.py`](cards.py) in a `setup` container (the Home Assistant image's
Python). It onboards the instance with the helpers from `hae2e.py`
(`HATREK_E2E_HA_URL` and `HATREK_E2E_HA_CONFIG` point them at the second
instance), adds an API-key entry with `api_keys.full` and a client credentials
entry with `oauth_admin_machine_client` from `.state.json` (read only), and
creates two dashboards: `trek-cards` with every card set explicitly and
`trek-strategy` with `strategy: {type: custom:trek}`. Its own state, including
the Home Assistant token, goes to `.cards-state.json` (gitignored).

`cards-test` runs [`frontend/tests/ha`](../../frontend/tests/ha) in the pinned
Playwright image in the same namespace, with the repository mounted and the
dependencies from `frontend/node_modules` (`mise run frontend-install`). It
checks the card values against the entity states, that the stats card leaves
out the statistics that are disabled by default, the strategy views, the
card editor, the card and dashboard pickers, Dutch strings and the absence of
console errors, and stores light and dark screenshots in
[`specs/002-trek-cards/evidence`](../../specs/002-trek-cards/evidence).
Rootless Docker cannot publish a port of a container that shares another
container's network namespace, so the card instance is not reachable from the
host; `./run.sh down` removes it as well.

## Findings (TREK 5.3.1)

### REST API (`/api/v1`)

- Read-only: `GET /api/v1/trips`, `/api/v1/trips/{id}`, `/api/v1/bucket-list`
  and `/api/v1/stats`. No other routes exist. An unknown `/api/v1/...` path
  returns **200 with the SPA HTML**, not a JSON 404.
- Authentication is `Authorization: Bearer trek_<48 hex>` or `X-API-Key: trek_...`,
  and both behave identically. Keys come from Settings > Integrations > API Keys
  (internal `POST /api/auth/api-tokens`), with a limit of 10 per user. Keys act as
  their owner and see trips the owner is a member of.
- Key scopes: `trips`, `days`, `places`, `notes`, `reservations`,
  `accommodations`, `travellers`, `bucket-list`, `stats`. Unlike OAuth scopes,
  they have no `:read` suffix.
- Errors are JSON `{"error", "code"}`:
  - no header, a non-`trek_` bearer, Basic auth, a TREK session JWT or an OAuth
    `trekoa_` token: 401 `API_TOKEN_REQUIRED`;
  - unknown `trek_` key: 401 `API_TOKEN_INVALID`;
  - missing scope: 403 `API_SCOPE_FORBIDDEN` with `required_scope`;
  - unknown or foreign trip: 404 `{"error":"Trip not found"}`; a non-numeric id
    gives 400 `Invalid trip id`; a bad `include` gives 400.
- Rate limit: 120 requests per minute **per key owner** (shared by all of a
  user's keys). Exceeding it returns 429
  `{"error":"Too many requests. Please slow down."}`. There are **no rate-limit
  or `Retry-After` headers** on `/api/v1`.
- `GET /trips` returns `{trips:[{id, title, description, start_date, end_date,
  currency, archived, updated_at}]}`, sorted by start date descending.
- `GET /trips/{id}` without `include` returns everything. `include` accepts
  `days,places,notes,reservations,accommodations,travellers`. The response has
  `days[]` (date, day_number, title, notes, `places[]`, `day_notes[]`,
  `reservations[]`), `unplanned_places[]`, `unscheduled_reservations[]`,
  `accommodations[]` and `travellers[]` (`{name, owner}`).
- `/api/v1` omits a lot: there are **no ids** for days, places or reservations,
  no confirmation numbers, no flight details, and no budget, packing or todos.
  Reservations only carry `type, title, location, time, end_time, status,
  notes`.
- `GET /bucket-list` returns `{items:[{name, lat, lng, country_code, notes,
  target_date}]}`.
- `GET /stats` returns `{total_trips, total_countries, total_cities,
  total_places, total_days, total_distance_km, last_trip, next_trip}`.
  `next_trip.days_until` is included.

### OAuth 2.1 authorization server

- Metadata is served at `/.well-known/oauth-authorization-server`,
  `/mcp/.well-known/oauth-authorization-server` and
  `/.well-known/openid-configuration` (which adds `userinfo_endpoint`). The
  issuer is `APP_URL`. Protected-resource metadata is at
  `/.well-known/oauth-protected-resource/mcp`, with resource `<APP_URL>/mcp`.
- Grants: `authorization_code` (PKCE `S256` only), `refresh_token` and
  `client_credentials`. Client auth is `client_secret_post` or `none`. There are
  35 scopes such as `trips:read` and `budget:read`; see
  `oauth_metadata.json`.
- **DCR is open and anonymous**: `POST /oauth/register` returns 201 and is
  limited to 20 per hour per IP (with `ratelimit-*` headers). The limit is the
  MCP SDK's default and lives in memory, so `run.sh test` restarts the stack first:
  every "Sign in again" registers a new client, and a few runs in a row would
  otherwise hit it.
  - Without `token_endpoint_auth_method`, it creates a confidential client
    (`trekcs_` secret that never expires). With `none`, it creates a public
    client.
  - Without `scope`, the client gets every scope except `plugins:use`.
  - Requested grant types are ignored. DCR clients only get
    `authorization_code` and `refresh_token`, so client_credentials needs a
    client created in the TREK UI (`POST /api/oauth/clients`).
  - Redirect URIs must be HTTPS, loopback HTTP (`127.0.0.1`/`localhost`, any
    port) or a private custom scheme. `https://my.home-assistant.io/redirect/oauth`
    is accepted. A LAN `http://` URI gets 400 `invalid_client_metadata`.
- **Consent is a SPA**. `GET /oauth/authorize` always redirects 302 to
  `/oauth/consent?...`, even with a session. The page calls:
  - `GET /api/oauth/authorize/validate?<same params>`, which returns
    `{valid, loginRequired}` when anonymous, or `{valid, client, scopes,
    consentRequired, scopeSelectable}` when logged in;
  - `POST /api/oauth/authorize` with the params plus `approved: true`. This
    needs the `trek_session` cookie and returns
    `{redirect: "<redirect_uri>?code=<64 hex>&state=..."}`.

  The consent step happens once. When a later request asks for the same scopes,
  `consentRequired` is false, but the user still has to be logged in.
- `resource` is optional and defaults to `<APP_URL>/mcp`. Granted scopes are the
  intersection of the requested scopes and the client's scopes.
- Codes are single-use and last 2 minutes. A replayed code or a wrong verifier
  returns 400 `invalid_grant`.
- Token responses are `{access_token: "trekoa_...", refresh_token: "trekrf_...",
  token_type: "Bearer", expires_in: 3600, scope}` with `Cache-Control: no-store`.
  Access tokens last 1 hour and refresh tokens 30 days.
- **Refresh tokens rotate on every use.** Reusing the previous one within 30
  seconds returns a fresh pair. Reusing it later returns 400 `invalid_grant` and
  **revokes the whole token family**, including the newest access and refresh
  tokens. An integration must persist the new refresh token immediately and
  must not refresh concurrently.
- `POST /oauth/revoke` (form `token`, `client_id`) returns 200 `{}`. Revoking a
  refresh token also kills its access tokens.
- client_credentials returns no refresh token and acts as the client's owner.
  Omitting `scope` grants all of the client's scopes. A bad secret returns 401
  `invalid_client`.
- `GET /oauth/userinfo` returns `{sub, email, email_verified,
  preferred_username}`. `sub` is the TREK user id as a string, useful as a
  unique id.
- **OAuth tokens are rejected by `/api/v1`** (401 `API_TOKEN_REQUIRED`) and by
  the internal `/api/*` API. They only work on `/mcp` and `/oauth/userinfo`.
- Other limits: `/oauth/token` 30 per minute per IP and client,
  `/oauth/authorize` 100 per 15 minutes.

### MCP (`POST /mcp`, streamable HTTP)

- The MCP addon must be enabled (`PUT /api/admin/addons/mcp`); otherwise `/mcp`
  returns 403.
- Accepted credentials are OAuth `trekoa_` tokens, legacy MCP tokens and TREK
  session JWTs. **REST `trek_` API keys are rejected (401).** Without a token
  the response is 401 with `WWW-Authenticate: Bearer realm="TREK MCP",
  resource_metadata="<APP_URL>/.well-known/oauth-protected-resource/mcp",
  error="invalid_token"`.
- `Accept: application/json, text/event-stream` is required (406 otherwise).
  Every response is SSE (`event: message` / `data: {...}`) and the stream closes
  after one message. There is no JSON response mode.
- `initialize` returns an `Mcp-Session-Id` header that must be sent on later
  requests. The server echoes `2024-11-05`, `2025-03-26`, `2025-06-18` and
  `2025-11-25`, and answers unknown versions with `2025-11-25`. Server info is
  `TREK MCP 1.0.0`, with `tools`, `resources` and `prompts` capabilities.
- Without a session: 400 `Server not initialized`. With an unknown or expired
  session: 404 `{"error":"Session not found"}`, so re-initialize then. If the
  token comes from a different client or has different scopes: 403. `DELETE /mcp`
  ends a session. Sessions idle out after 1 hour, with at most 20 per user
  (the oldest is evicted). The limit is 300 requests per minute per user.
- **The tool list depends on scopes.** The read scopes above give 114 tools,
  `trips:read budget:read` gives 38 and a session JWT gives 427. Calling a tool
  outside the scope returns a tool error such as `Tool create_trip not found`.
- Tool results are `result.content[0].text` holding a JSON string. Errors set
  `isError: true`.
- Useful read tools, with data `/api/v1` lacks:
  - `list_trips`, `get_trip_summary` (members, days, accommodations,
    reservations, budget, packing and todos in one call);
  - `list_reservations` and `list_upcoming_reservations` (ids, status,
    confirmation numbers, flight `details`, across trips);
  - `list_budget_items` (`{currency, total, by_category, items, people}`, with
    totals converted into the trip currency);
  - `list_packing_items` (`checked`, `quantity`) and `list_todos` (`checked`,
    `priority`, `due_date`);
  - `get_atlas_stats`, `list_notifications`,
    `get_unread_notification_count`, `list_bucket_list`.
- Resources include `trek://trips`, `trek://trips/{tripId}`,
  `trek://bucket-list`, `trek://atlas/stats` and
  `trek://notifications/in-app`. The server also offers prompts such as
  `trip-summary`.

### Pocket ID SSO and other surprises

- SSO login works without a browser or passkey:
  1. Mint a one-time code with
     `POST /api/admin/users/{id}/one-time-access-token` with body
     `{"ttl": "15m"}` and header `X-API-Key: <STATIC_API_KEY>`.
  2. Redeem it with `POST /api/one-time-access-token`, which sets the Pocket ID
     session cookie.
  3. Follow TREK `GET /api/auth/oidc/login` through Pocket ID `/authorize`
     (the client has `isPublic: false`, PKCE and skip-consent) to TREK's
     callback, which redirects to `/login?oidc_code=...`.
  4. `GET /api/auth/oidc/exchange?code=...` sets `trek_session`.

  TREK auto-registers OIDC users and takes the username from the display name.
- TREK's login, API-key and password routes share one in-memory limiter of 5
  attempts per 15 minutes per IP. The scripts cache session cookies in
  `.state.json` to stay under it. Recreating the container resets it.
- The bootstrap admin has `must_change_password: true`, but the API works
  regardless.
- Creating an accommodation also creates a linked `hotel` reservation.
- Todo `priority` is an integer from 0 to 3.

### Home Assistant 2026.12

- Without `my` (and so without `default_config`), the OAuth redirect URI comes
  from the `HA-Frontend-Base` request header, giving
  `http://127.0.0.1:18123/auth/external/callback`. The tests send it on flow
  requests, as the frontend does.
- An `http:` block in `configuration.yaml` is migrated into `.storage/http` as a
  pending config. Unless it is confirmed in the UI within five minutes, Home
  Assistant reverts to the stable config (port 8123 here) and restarts. The
  stack sets the `SETUP_PORT=18123` environment variable instead, which changes
  the default port of a fresh install.
- `GET /api/config/config_entries/flow/<id>` runs the next step, so call it only
  once after the external callback. In-progress flows are listed over the
  websocket (`config_entries/flow/progress`), not REST.
- TREK's consent page drops `response_type` from the redirect and the SPA adds
  `response_type=code` back before calling `/api/oauth/authorize/validate`.
