# Implementation Plan: TREK integration for Home Assistant

**Branch**: `001-trek-integration` | **Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md)

## Summary

A HACS custom integration, `custom_components/trek`, polls one TREK account
per config entry through a single `DataUpdateCoordinator` and exposes the
result as sensors, a binary sensor, a calendar and to-do lists. Two
credential types feed one typed client layer:

- **API key** → TREK public REST API `/api/v1` (trips with itinerary,
  bookings and stays, statistics, bucket list).
- **OAuth 2.1** (authorization code + PKCE via TREK's own authorization
  server, with the client registered automatically through dynamic client
  registration; or machine client credentials) → TREK's MCP endpoint `/mcp`,
  which serves the same trip data plus budget, packing, to-dos and
  notifications. Identity providers configured in TREK (Pocket ID) are used
  transparently on TREK's login page.

Both transports map into the same domain model (see
[data-model.md](./data-model.md)), so entities do not care how data arrived.
A containerised end-to-end suite runs pinned TREK, Pocket ID and Home
Assistant images and drives both setup paths.

## Technical Context

**Language/Version**: Python 3.14.11 (Home Assistant 2026.10+ runtime)

**Primary Dependencies**: Home Assistant core helpers only (aiohttp via the
shared client session, `config_entry_oauth2_flow` with
`LocalOAuth2ImplementationWithPkce`, `DataUpdateCoordinator`). No new PyPI
requirements in `manifest.json`; the MCP client is a small, typed JSON-RPC
over streamable HTTP implementation.

**Storage**: Config entry data/options only; no files, no extra stores.

**Testing**: pytest with `pytest-homeassistant-custom-component`
(`aioclient_mock`, offline, sockets disabled), fixtures captured from TREK
5.3.1 in the E2E environment; mypy strict; ruff. E2E: Docker Compose with
`mauriceboe/trek:5.3.1`, `ghcr.io/pocket-id/pocket-id:v3.5.0`,
`ghcr.io/home-assistant/home-assistant:2026.12.3`, pinned by digest, driven by
a repository-local Python harness through Home Assistant's REST/WebSocket API.

**Target Platform**: Home Assistant OS / Container / Core ≥ 2026.10.0 on any
architecture; TREK ≥ 5.3.1.

**Project Type**: Home Assistant custom integration (HACS).

**Performance Goals**: API-key refresh = 1 trips list + 1 detail request per
current/next trip + 1 stats + 1 bucket list, at most 6 requests per refresh
(≤ 0.4 req/min at the 15-minute default, under 1% of the 120/min limit).
OAuth refresh: one MCP session with at most 8 tool calls.

**Constraints**: Read-only scopes; no internal TREK endpoints; tokens never
logged; recorder-excluded attributes for lists; booking times interpreted in
the HA time zone because TREK v1 omits offsets.

**Scale/Scope**: Typical personal account: tens of trips, hundreds of places;
calendar windows are filtered in memory from the coordinator snapshot.

## Constitution Check

_GATE: Must pass before Phase 0 research. Re-check after Phase 1 design._

| Principle                         | Gate                                                                                                                                 | Status                                                                 |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------- |
| I. Stable, respectful use of TREK | Only `/api/v1`, `/mcp`, `/oauth/*`, `/.well-known/*`, `/api/health`; one coordinator; bounded requests; 429 + `Retry-After` honoured | Pass                                                                   |
| II. Secure, least-privilege auth  | API key + OAuth (PKCE, DCR) + client credentials; read scopes only; redacted diagnostics; reauth                                     | Pass                                                                   |
| III. Honest HA behaviour          | Config/reauth/reconfigure/options flows, `runtime_data`, translations, distinct "no trip" state, recorder exclusions                 | Pass                                                                   |
| IV. Evidence before delivery      | Offline tests ≥95% per module, config flow 100%; E2E with Pocket ID before delivery                                                  | Pass (gated in tasks)                                                  |
| V. Reproducible delivery          | Spec Kit artifacts, mise, uv.lock, digest-pinned images, SHA-pinned actions; no shipping without sign-off                            | Pass; signing unavailable in this environment, so nothing is committed |

Post-design re-check: pass. The MCP transport is the one notable piece of
complexity; it is justified in Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/001-trek-integration/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── trek-rest-v1.md       # consumed TREK REST contract
│   ├── trek-mcp.md           # consumed TREK MCP/OAuth contract
│   └── ha-entities.md        # exposed entity contract
├── checklists/requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
custom_components/trek/
├── __init__.py          # entry setup/unload, OAuth implementation registration
├── manifest.json
├── const.py
├── api/
│   ├── __init__.py      # public client surface (TrekClient protocol, errors)
│   ├── errors.py
│   ├── models.py        # frozen dataclasses: Trip, Day, Reservation, ...
│   ├── rest.py          # /api/v1 client (API key)
│   ├── mcp.py           # streamable-HTTP JSON-RPC MCP client
│   └── mcp_client.py    # TREK MCP tools → domain models (OAuth)
├── oauth.py             # PKCE implementation, DCR, client-credentials token source
├── coordinator.py       # TrekCoordinator → TrekSnapshot, focus-trip logic
├── config_flow.py       # user, api_key, oauth, client_credentials, reauth, reconfigure, options
├── entity.py            # base entity + device info
├── sensor.py
├── binary_sensor.py
├── calendar.py
├── todo.py
├── diagnostics.py
├── icons.json
├── strings.json
├── translations/{en,nl}.json
└── quality_scale.yaml

tests/
├── conftest.py
├── fixtures/trek/       # sanitized captures from TREK 5.3.1
├── api/                 # client + model parsing tests
├── test_config_flow.py
├── test_init.py
├── test_coordinator.py
├── test_sensor.py ... test_todo.py
├── test_diagnostics.py
└── e2e/                 # compose.yaml, seed.py, probe.py, run.sh, test_e2e.py

docs/dashboard.md        # built-in card dashboard example
```

**Structure Decision**: Single HA custom integration with an HA-independent
`api/` package (typed, unit-tested on its own) underneath HA glue modules.
This mirrors `DevSecNinja/home-assistant-ovapi` and keeps a future PyPI split
cheap.

## Complexity Tracking

| Violation                           | Why Needed                                                                           | Simpler Alternative Rejected Because                                                                                                     |
| ----------------------------------- | ------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------- |
| Second transport (MCP) next to REST | OAuth tokens are only accepted by `/mcp`, and budget/packing/to-dos exist only there | REST-only would drop OAuth/Pocket ID and the P3 data; adding the `mcp` PyPI SDK would pull a large dependency tree into every HA install |
| Dynamic client registration         | Users should not create OAuth clients by hand (SC-002)                               | `application_credentials` requires copying a client ID per instance                                                                      |
