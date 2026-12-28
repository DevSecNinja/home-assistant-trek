# Tasks: Bundled TREK Lovelace cards and dashboard strategy

**Input**: Design documents from `specs/002-trek-cards/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

Tests are mandatory (constitution IV).

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [x] T001 Amend the constitution to 1.2.0: a bundled, read-only card is in scope
- [x] T002 Pin Node in `.mise.toml`; add `frontend-*` tasks and wire `frontend-check` and `frontend-test` into `check`
- [x] T003 [P] `frontend/package.json`, `package-lock.json`, `.npmrc` (exact versions), `tsconfig.json`, ESLint and Prettier config
- [x] T004 [P] Vite library build into `custom_components/trek/www/trek-cards.js` and `scripts/check-package.mjs` (size, elements, forbidden APIs)

## Phase 2: Foundational

- [x] T005 Serve and register the bundle: `custom_components/trek/frontend.py`, `async_setup` in `__init__.py`, manifest dependencies; tests in `tests/test_frontend.py`
- [x] T006 Account discovery `frontend/src/registry.ts` with tests `tests/unit/registry.test.ts`
- [x] T007 [P] Localisation and formatting `localize.ts`, `format.ts` with tests `tests/unit/format.test.ts`
- [x] T008 [P] View models `model.ts` with tests `tests/unit/model.test.ts`
- [x] T009 Shared card base `base.ts` (config validation, account selection, message states, grid options) and styles

## Phase 3: US2 Trip card (P1)

- [x] T010 [US2] `cards/trip.ts`: current trip with day X of Y, or next trip countdown, facts and next booking; component tests

## Phase 4: US1 Dashboard strategy (P1)

- [x] T011 [US1] `strategy.ts` and registration in `index.ts` (`customCards`, `customStrategies`); tests `tests/unit/strategy.test.ts`, `register.test.ts`

## Phase 5: US3 to US5 Other cards (P2)

- [x] T012 [P] [US3] `cards/bookings.ts`: calendar endpoint, grouping per day, type icons, limits
- [x] T013 [P] [US4] `cards/stats.ts`: tiles opening more-info
- [x] T014 [P] [US5] `cards/packing.ts`: progress, open items via `todo/item/list`, OAuth hint

## Phase 6: US6 Editors (P2)

- [x] T015 [US6] `editor.ts`: account select, title (default as placeholder), card limits; `getConfigElement` and `getStubConfig`; tests `tests/components/editor.test.ts`

## Phase 7: Evidence and delivery

- [x] T016 Playwright harness and specs `frontend/tests/{harness,browser}`: phone and tablet, light and dark, axe, overflow, Dutch, editor
- [x] T017 Live run: `tests/e2e/compose.cards.yaml`, `cards.py`, `run.sh cards-up|cards-test|cards-down`, specs in `frontend/tests/ha`; screenshots in `evidence/`
- [x] T018 CI job `frontend` in `.github/workflows/ci.yml` (check, Vitest, harness, reproducible bundle); lefthook `frontend` command
- [x] T019 [P] Docs: README cards section, `docs/dashboard.md` (strategy and cards first, YAML fallback), `tests/e2e/README.md`, `quality_scale.yaml`

## Dependencies

T001–T004 before everything; T005–T009 before the cards; T011 needs T010 and
T012–T014 to compose its views; T016–T017 need the build.
