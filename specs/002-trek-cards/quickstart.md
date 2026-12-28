# Quickstart: TREK cards

## Use them

1. Install or update the TREK integration (HACS) and restart Home Assistant.
   The cards load automatically; there is no resource to add.
2. Settings > Dashboards > Add dashboard > **TREK** (under community
   dashboards) for a ready-made dashboard, or edit any dashboard > Add card >
   search "TREK" for single cards.
3. With several TREK accounts, pick the account in the card editor.

## Develop

```sh
mise install                 # Node 24.24.0 and the other pinned tools
mise run frontend-install    # npm ci from frontend/package-lock.json
mise run frontend-check      # tsc, ESLint, Prettier
mise run frontend-test       # Vitest with coverage thresholds
mise run frontend-build      # writes custom_components/trek/www/trek-cards.js
mise run frontend-browser    # build + Playwright harness (headless Chromium)
```

Commit the rebuilt `custom_components/trek/www/trek-cards.js` with the
sources; CI fails when it is out of date.

The harness alone, for manual checks: `cd frontend && npm run harness`, then
open `http://127.0.0.1:4174/tests/harness/?theme=dark&accounts=oauth,apikey`
(query options: `theme`, `accounts`, `lang`, `trip`, `device`, `cards`).

When Chromium does not start on the host (missing system libraries), run the
harness tests in the pinned Playwright image:

```sh
docker run --rm --ipc=host -v "$PWD":/repo -w /repo/frontend \
  mcr.microsoft.com/playwright:v1.66.1-noble npx playwright test
```

## Live test against Home Assistant

Needs the end-to-end stack from `tests/e2e/run.sh up` running and seeded, and
`mise run frontend-install`. This does not touch that stack's Home Assistant.

```sh
tests/e2e/run.sh cards-up     # second HA on 18124, two TREK entries, dashboards
tests/e2e/run.sh cards-test   # Playwright; screenshots to specs/002-trek-cards/evidence
tests/e2e/run.sh cards-down   # remove the second HA and its state
```
