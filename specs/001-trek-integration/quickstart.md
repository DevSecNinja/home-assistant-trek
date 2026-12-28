# Quickstart: validate the TREK integration

## Prerequisites

- `mise` (installs the pinned Python, uv and linters from `.mise.toml`)
- Docker with Compose v2 for the end-to-end suite

## Offline checks (every change)

```sh
mise install
mise run install      # uv sync --locked
mise run test         # pytest, offline, coverage gate 95%
mise run test-minimum # same suite on the minimum supported HA
mise run typecheck    # mypy strict
mise run lint
```

Expected: all green; `custom_components/trek/config_flow.py` at 100% coverage.

## End-to-end (before delivering client, auth or entity changes)

```sh
mise run e2e
```

This starts pinned TREK, Pocket ID and Home Assistant containers on loopback,
seeds three trips (past, current, upcoming) with bookings, budget, packing and
to-dos, then verifies:

1. API-key setup through the HA config flow API creates the entry and the
   sensors match the seeded data ([entity contract](./contracts/ha-entities.md)).
2. OAuth setup: dynamic registration, TREK consent with login delegated to
   Pocket ID, callback into HA; extras entities appear.
3. Machine-client (client credentials) setup works.
4. Revoking the OAuth grant leads to a reauth flow; completing it recovers.
5. Calendar and to-do services return the seeded events and items.
6. Diagnostics contain none of the secrets in `tests/e2e/.state.json`.

Details and teardown: [`tests/e2e/README.md`](../../tests/e2e/README.md).

## Manual smoke test

1. Copy `custom_components/trek` into a Home Assistant config directory.
2. Settings → Devices & services → Add integration → TREK.
3. Enter the TREK URL and pick API key or "Sign in with TREK".
4. Add the [dashboard example](../../docs/dashboard.md).
