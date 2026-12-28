# Tasks: TREK integration for Home Assistant

**Input**: Design documents from `specs/001-trek-integration/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

Tests are mandatory (constitution IV). Work streams map to parallel agents
with disjoint files: **A** = API clients, **B** = HA core (flows, OAuth,
coordinator), **C** = entities, **D** = end-to-end and docs.

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [x] T001 Initialise Spec Kit, constitution and pinned tooling (`.mise.toml`, `pyproject.toml`, `uv.lock`, `lefthook.yml`)
- [x] T002 [P] CI (`.github/workflows/ci.yml`), release-please config, `hacs.json`
- [x] T003 [P] E2E stack, seeding and probing (`tests/e2e/compose.yaml`, `seed.py`, `probe.py`) and fixtures in `tests/fixtures/trek/`

## Phase 2: Foundational (blocks all stories)

- [x] T004 Domain model, client protocol and errors in `custom_components/trek/api/{models,__init__,errors}.py`
- [x] T005 Shared constants and snapshot/runtime contract in `custom_components/trek/{const,data}.py`
- [x] T006 [P] (A) Payload parsing helpers (dates, naive datetimes, 0/1 booleans) in `custom_components/trek/api/_parse.py` with tests in `tests/api/test_parse.py`
- [x] T007 [P] (B) `manifest.json`, `strings.json`, `translations/en.json`, `translations/nl.json` covering config, options, issues, exceptions and all entity names from `contracts/ha-entities.md`

## Phase 3: US1 — API key setup and travel at a glance (P1) MVP

- [x] T008 [P] [US1] (A) REST client `custom_components/trek/api/rest.py` implementing `TrekClient`, tests `tests/api/test_rest.py` against fixtures
- [x] T009 [US1] (B) Coordinator `custom_components/trek/coordinator.py` (classification, focus, departure/return, next reservation, midnight refresh, backoff), tests `tests/test_coordinator.py`
- [x] T010 [US1] (B) Config flow user + api_key steps, duplicate handling, error mapping in `custom_components/trek/config_flow.py`, tests `tests/test_config_flow.py`
- [x] T011 [US1] (B) Entry setup/unload in `custom_components/trek/__init__.py`, tests `tests/test_init.py`
- [x] T012 [P] [US1] (C) Base entity `entity.py` and stats/trip sensors in `sensor.py`, tests `tests/test_sensor.py`

## Phase 4: US2 — Automate on travel status (P1)

- [x] T013 [P] [US2] (C) `binary_sensor.py` travelling, timestamp sensors, tests `tests/test_binary_sensor.py`

## Phase 5: US7 — Maintain the connection (P2)

- [x] T014 [US7] (B) Reauth, reconfigure and options flow (scan interval, include archived) in `config_flow.py`
- [x] T015 [P] [US7] (B) `diagnostics.py` with redaction, tests `tests/test_diagnostics.py`

## Phase 6: US3 — Calendar (P2)

- [x] T016 [P] [US3] (C) `calendar.py` per contract, tests `tests/test_calendar.py`

## Phase 7: US4 — OAuth and Pocket ID (P2)

- [x] T017 [P] [US4] (A) MCP transport `custom_components/trek/api/mcp.py` (SSE, sessions, re-init on 404) and `api/mcp_client.py` implementing `TrekClient`, tests `tests/api/test_mcp.py`
- [x] T018 [US4] (B) `oauth.py`: discovery, DCR, PKCE implementation, serialised token refresh, client-credentials token source; tests `tests/test_oauth.py`
- [x] T019 [US4] (B) Config flow OAuth and client-credentials steps; reauth for both
- [x] T020 [US4] (D) E2E: OAuth setup through Pocket ID SSO, client credentials, revocation → reauth

## Phase 8: US5 — Budget, packing, to-dos (P3)

- [x] T021 [P] [US5] (C) Extras sensors and `todo.py`, tests `tests/test_todo.py`

## Phase 9: US6 — Dashboard (P3)

- [x] T022 [P] [US6] (D) `docs/dashboard.md` using built-in cards; verified in E2E HA instance

## Phase 10: Polish

- [x] T023 (D) `tests/e2e/test_e2e.py` + `run.sh`: API-key setup, entity values vs seed, calendar/todo service calls, diagnostics secret scan
- [x] T024 [P] `README.md`, `icons.json`, `quality_scale.yaml`
- [ ] T025 Coverage ≥95% per module, config flow 100%, mypy strict, ruff, lint; `/speckit-analyze` and `/speckit-converge`

## Phase 11: Missing scopes

Found in use: unticking `reservations:read` on TREK's consent page created the
entry silently and the booking sensors showed `unknown`. See research R11.

- [x] T026 (A) Scope to feature map `custom_components/trek/scopes.py`; `TrekClient.granted_scopes` from the OAuth token, the client-credentials token (narrowing refused scopes) and an API-key probe in `api/rest.py`; tests `tests/test_scopes.py`, `tests/api/test_rest.py`, `tests/api/test_oauth.py`, `tests/test_oauth.py`
- [x] T027 (B) Config flow `missing_scopes_<auth_kind>` menus (continue, sign in again, change credentials) after setup, reauth and reconfigure; required scopes keep `missing_scope`; tests `tests/test_config_flow.py`
- [x] T028 (B) Reconfigure menu (`reconfigure_url`, `reconfigure_sign_in`) and re-registration of the DCR client when `OAUTH_SCOPES` grows (`oauth_client_scopes` in entry data); tests `tests/test_config_flow.py`
- [x] T029 (B) Coordinator skips data of missing scopes; repair issue `missing_scopes_<entry_id>` in `issues.py` with fix flow `repairs.py` that starts reauth (`reauth_scopes_<auth_kind>`); diagnostics list granted and missing scopes; tests `tests/test_repairs.py`
- [x] T030 [P] (C) Sensors and to-do lists fed only by a missing scope are not created; tests `tests/test_repairs.py`
- [x] T031 [P] (B) Strings for the new steps and issue, each explaining the optional scopes of its credential type (placeholders are not translated for the viewer), in `strings.json`, `translations/en.json`, `translations/nl.json`
- [x] T032 (D) E2E `test_oauth_unticked_scope` (consent with `reservations:read` unticked, continue, repair issue, sign in again) and `approve_consent(scopes=...)`; not run yet
- [x] T033 [P] (D) Contracts, data model, README troubleshooting note
- [x] T034 (B) Translated scope legends per credential type instead of the `{features}` placeholder, which was rendered in the server language; tests `tests/test_scopes.py`
- [x] T035 (B) Signing in again on request registers a new DCR client so TREK shows its consent page, switches the entry only after success and revokes the old and any unused tokens (`api/oauth.py` `async_revoke_token`); research R12; tests `tests/test_config_flow.py`, `tests/api/test_oauth.py`, E2E `test_oauth_unticked_scope`

## Dependencies

T004–T005 → everything. T008 + T009 → T010–T012. T017 → T018–T019 → T020.
T026 → T027–T030 → T032. T028 → T035.
Stories US1/US2/US3/US5 entity work (C) only needs T005 and can mock the
coordinator snapshot.
