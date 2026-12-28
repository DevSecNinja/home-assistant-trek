# Research: Bundled TREK Lovelace cards

## Delivery of the bundle

- **Decision**: the integration registers a static path
  `/trek_static/trek-cards.js` and calls `frontend.add_extra_js_url` in
  `async_setup`, with `?v=<version>-<sha256[:12]>`.
- **Rationale**: one HACS install gives working cards; no Lovelace resource
  to add or keep in sync. The digest also busts caches for rebuilds under an
  unchanged version (development, re-downloads). `async_setup` runs once per
  start, so several entries do not register twice.
- **Alternatives**: a Lovelace resource created through the
  `lovelace/resources` collection (fails in YAML-mode dashboards, needs admin,
  leaves stale resources on removal); a separate HACS plugin repository (two
  installs, version skew).

## Committed build output

- **Decision**: commit `custom_components/trek/www/trek-cards.js`; CI rebuilds
  it and fails on any diff.
- **Rationale**: HACS integrations install the repository tree at a tag, so
  the file must be in the tree. lovelace-ovapi commits `dist/` for the same
  reason and checks reproducibility the same way.
- **Alternatives**: build in release-please (needs a release zip and
  `zip_release` in hacs.json, untestable from a branch install).

## Entity discovery

- **Decision**: `config/entity_registry/list`, platform `trek`, unique ID
  `<entry_id>_<key>`; fall back to `hass.entities` (platform plus
  translation key) when the call is not allowed.
- **Rationale**: the unique ID is the stable identity from the entity
  contract; entity IDs can be renamed and translated.
- **Alternatives**: entity ID prefixes (break on rename or a second account);
  device attributes (not exposed on states).

## Bookings source

- **Decision**: `GET /api/calendars/<entity_id>?start&end` through
  `hass.callApi`.
- **Rationale**: the calendar entity already has bookings, stays and trips
  with stable UIDs, for both API-key and OAuth entries. No new backend API.
- **Alternatives**: a websocket subscription or new entity attributes
  (backend changes, out of scope).

## Packing and to-dos

- **Decision**: `todo/item/list` over the websocket for the packing and to-do
  entities, refreshed when the entity state changes and every 15 minutes.
- **Rationale**: the standard to-do API; items are not in the states.
- API-key entries have no such entities; the card shows a hint instead.

## Dashboard strategy

- **Decision**: `ll-strategy-dashboard-trek` with static `generate`, and an
  entry in `window.customStrategies` with `strategyType: "dashboard"` so it
  appears under "Community dashboards" in "Add dashboard".
- **Rationale**: the documented HA frontend mechanism for custom strategies.
  Sections views with heading cards match the default dashboard style.

## Tooling

- Lit + TypeScript + Vite library build, Vitest with happy-dom, Playwright with
  axe: same stack and versions as DevSecNinja/lovelace-ovapi at the time of
  writing.
- Playwright cannot start Chromium on hosts without its system libraries; the
  live and harness runs use the pinned `mcr.microsoft.com/playwright` image,
  CI uses `playwright install --with-deps chromium`.
- Live tests run a second Home Assistant in TREK's network namespace (rootless
  Docker cannot publish ports of such a container), so the setup script and
  Playwright run in containers in that namespace too.
