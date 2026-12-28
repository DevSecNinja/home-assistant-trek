# Evidence: TREK cards in a real Home Assistant

Screenshots from `frontend/tests/ha/cards.spec.ts`, run by
`tests/e2e/run.sh cards-test` on 2026-12-28 against Home Assistant 2026.12.3
(pinned image) with the integration from this branch, the seeded TREK stack
and two entries: the admin's OAuth machine client ("TREK admin", with packing
and to-dos) and the SSO user's API key ("TREK 127.0.0.1"). Chromium 1280×900,
time zone Europe/Amsterdam. All 7 tests passed with no browser console errors.

| File                         | Shows                                                                                 |
| ---------------------------- | ------------------------------------------------------------------------------------- |
| `ha-cards-light.png`         | all four cards for the OAuth entry, plus trip, packing hint and stats for the API key |
| `ha-cards-dark.png`          | the same in the dark theme                                                            |
| `ha-cards-nl-light.png`      | the same with Home Assistant in Dutch                                                 |
| `ha-strategy-light.png`      | the `custom:trek` dashboard, "TREK admin" view                                        |
| `ha-strategy-dark.png`       | the same in the dark theme                                                            |
| `ha-editor-light.png`        | the stats card's visual editor with the account picker                                |
| `ha-add-dashboard-light.png` | "TREK" offered under community dashboards in "Add dashboard"                          |

Checked values: trip name and "Day X of Y" against `current_trip` and
`current_trip_day`; every stats tile against its sensor; "N of M packed"
against `packing_progress`; the OAuth hint on the API-key entry; one view per
account in the strategy, with the packing section only for the OAuth entry.

The offline harness (`npm run test:browser`, 16 runs: phone and tablet, light
and dark) adds axe checks with no violations and no horizontal overflow; its
screenshots are Playwright attachments, not stored here.
