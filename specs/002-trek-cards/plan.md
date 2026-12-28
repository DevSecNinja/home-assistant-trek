# Implementation Plan: Bundled TREK Lovelace cards and dashboard strategy

**Branch**: `001-trek-integration` | **Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md)

## Summary

Four read-only Lovelace cards, a shared visual editor and a `custom:trek`
dashboard strategy, written in TypeScript with Lit and bundled by Vite into a
single ES module that the integration serves and loads on every dashboard.
Cards discover TREK entities through the entity registry and render them with
HA theme variables. The approach and tooling mirror
DevSecNinja/lovelace-ovapi (Lit, Vite library build, committed reproducible
bundle, Vitest on happy-dom, Playwright harness with axe), adapted to a card
that ships inside the integration rather than as a separate HACS plugin.

## Technical Context

**Language/Version**: TypeScript 6.0 on Node 24.24.0 (pinned in `.mise.toml`);
Python 3.14 for the registration hook.

**Primary Dependencies**: `lit` 3.3.3 (bundled). Dev: Vite 8, Vitest 5 with
happy-dom and v8 coverage, Playwright 1.66 with `@axe-core/playwright`,
ESLint 10 with typescript-eslint, Prettier 3. All pinned exactly with
`frontend/package-lock.json`; `.npmrc` sets `save-exact` and `engine-strict`.

**Storage**: none. Cards keep fetched calendar events and to-do items in
memory only.

**Testing**:

- Vitest unit tests (registry, formatting, model, strategy, registration) and
  component tests that mount every card and the editor against a fake `hass`.
- Playwright harness (`frontend/tests/harness`): the production bundle on a
  synthetic Home Assistant in headless Chromium, phone and tablet, light and
  dark, with axe and overflow checks.
- Live Playwright run (`frontend/tests/ha`) against a real, pinned Home
  Assistant with two TREK entries, from `tests/e2e/run.sh cards-test`.
- Python: `tests/test_frontend.py` for the static path and the extra JS URL.

**Target Platform**: Home Assistant 2026.10+ frontend (modern evergreen
browsers, ES2022).

**Performance Goals**: bundle under 60 KiB gzip (19 KiB today); cards
re-render only when their own entities or the locale change; calendar and
to-do reads at most every 15 minutes per card plus on entity change.

**Constraints**: read-only; no external network requests; no changes to
entities or the API layer; Python coverage stays at 100%.

## Constitution Check

| Principle                         | Status                                                                                               |
| --------------------------------- | ---------------------------------------------------------------------------------------------------- |
| I. Stable, respectful use of TREK | Pass. Cards never contact TREK; they read Home Assistant state only.                                 |
| II. Secure authentication         | Pass. No credentials in the frontend; uses the logged-in HA connection.                              |
| III. Honest HA behaviour          | Pass. Unavailable entities show as unavailable; read-only.                                           |
| IV. Evidence before delivery      | Pass. Unit, component, harness and live Playwright evidence in [evidence/](./evidence/).             |
| V. Reproducible delivery          | Pass. Pinned Node and npm packages, lockfile, SHA-pinned actions, reproducible bundle checked in CI. |
| Scope                             | Amended to 1.2.0: a bundled read-only card is now in scope (it was "tracked separately" in 1.1.0).   |

## Project Structure

```text
custom_components/trek/
├── frontend.py            # static path + add_extra_js_url (new)
├── __init__.py            # async_setup registers the frontend once
├── manifest.json          # dependencies: auth, http; after_dependencies: frontend
└── www/trek-cards.js      # committed build output (HACS installs this)

frontend/
├── package.json, package-lock.json, .npmrc, tsconfig.json
├── vite.config.ts         # lib build into ../custom_components/trek/www
├── vitest.config.ts, playwright.config.ts, playwright.ha.config.ts
├── eslint.config.js, .prettierrc.json
├── scripts/check-package.mjs  # size, element names, forbidden APIs
├── src/
│   ├── index.ts           # registration (customElements, customCards, customStrategies)
│   ├── registry.ts        # account discovery
│   ├── model.ts           # entity → view models
│   ├── format.ts, localize.ts, styles.ts, types.ts
│   ├── base.ts            # shared card base class
│   ├── editor.ts          # shared visual editor
│   ├── strategy.ts        # custom:trek
│   └── cards/{trip,bookings,stats,packing}.ts
└── tests/{fixtures,unit,components,harness,browser,ha}

tests/e2e/
├── compose.cards.yaml     # extra HA on 18124 in TREK's network namespace
└── cards.py               # onboarding, TREK entries and dashboards
```

**Structure Decision**: the frontend lives in `frontend/` with its own
toolchain, and builds straight into the integration package so the HACS
download (the repository at the release tag) contains the bundle.

## Complexity Tracking

| Choice                              | Why                                                                                       | Simpler alternative rejected because                                       |
| ----------------------------------- | ----------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| Committed bundle                    | HACS serves the repository contents; there is no release build step for integrations.     | Building in a release asset needs a zip release and a different HACS mode. |
| Separate cards HA for live tests    | The user's demo HA must stay untouched.                                                   | Reusing the demo HA would change its dashboards and entries.               |
| Playwright in its container locally | Host lacks Chromium system libraries; the pinned image has them and matches CI's version. | Installing system packages needs root.                                     |
