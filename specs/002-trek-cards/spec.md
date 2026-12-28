# Feature Specification: Bundled TREK Lovelace cards and dashboard strategy

**Feature Branch**: `001-trek-integration` (feature directory `002-trek-cards`)
**Created**: 2026-12-28
**Status**: Draft
**Input**: User description: "Custom Lovelace cards bundled in the integration
(the integration serves the JS and registers it automatically, no manual
resource setup, one HACS install): a trip hero card, an upcoming bookings
timeline, a statistics card, a packing and to-do card with a graceful hint for
API-key entries, and a `custom:trek` dashboard strategy that builds a full
dashboard per TREK account. Cards find their entities by config entry or
device, have visual editors, English and Dutch strings, light and dark themes,
and are read-only."

## User Scenarios & Testing _(mandatory)_

### User Story 1 - A TREK dashboard in two clicks (Priority: P1)

A user who installed the TREK integration opens Settings > Dashboards > Add
dashboard, picks "TREK" under community dashboards and gets a dashboard with
one view per TREK account: the trip hero, upcoming bookings, packing and
to-dos (when available), statistics and the trips calendar.

**Why this priority**: It turns the entities into something useful without any
YAML or resource setup, which is the main gap after the first release.

**Independent Test**: With two TREK entries (one OAuth, one API key), add the
strategy dashboard; it shows two views named after the accounts, the API-key
view has no packing section, and no browser console errors appear.

**Acceptance Scenarios**:

1. **Given** the integration is installed and loaded, **When** the user opens
   "Add dashboard", **Then** "TREK" is offered without adding a resource.
2. **Given** one TREK account, **When** the strategy dashboard renders, **Then**
   it has a single view at path `trek` with the Trip, Packing (if available),
   Statistics and Calendar sections.
3. **Given** several accounts, **When** the dashboard renders, **Then** each
   account gets a view titled with its device name.
4. **Given** no TREK account, **When** the dashboard renders, **Then** it shows
   a hint to add the integration instead of failing.

---

### User Story 2 - See the trip at a glance (Priority: P1)

The trip card shows the current trip with "Day X of Y" and progress, or else
the next trip with a countdown, its dates, departure, return, budget and the
next booking.

**Independent Test**: Against seeded trips, the card's name, day counter and
next booking match the sensor states.

**Acceptance Scenarios**:

1. **Given** the user is travelling, **When** the card renders, **Then** it
   shows "Current trip", the trip name, the date range and "Day X of Y" with a
   progress bar whose value matches `current_trip_day`.
2. **Given** an upcoming trip only, **When** the card renders, **Then** it
   shows "Next trip" and "Today", "Tomorrow" or "In N days".
3. **Given** no trips, **When** the card renders, **Then** it says so.

---

### User Story 3 - Upcoming bookings timeline (Priority: P2)

The bookings card lists the bookings of the next days from the TREK calendar,
grouped per day, each with a type icon, time, type and location.

**Acceptance Scenarios**:

1. **Given** bookings and stays in the next 14 days, **When** the card renders,
   **Then** each appears once under its day with the right icon (flight,
   train, hotel, restaurant, check-in, check-out and others); trip events are
   left out.
2. **Given** the user sets `days` and `max_items`, **Then** the window and the
   number of shown bookings follow, with "and N more" for the rest.

---

### User Story 4 - Statistics tiles (Priority: P2)

The stats card shows tiles for countries, cities, places, days, distance,
trips and bucket list; each tile opens the entity's more-info dialog.

---

### User Story 5 - Packing and to-dos (Priority: P2)

The packing card shows packing and to-do progress with the open items read
from the to-do entities. For API-key entries, which have no packing or to-do
entities, it shows a hint that these need OAuth.

---

### User Story 6 - Configure without YAML (Priority: P2)

Each card appears in the card picker with a preview and has a visual editor
to choose the TREK account, the title and the card's limits.

**Acceptance Scenarios**:

1. **Given** one account, **When** the card is added, **Then** it works without
   choosing anything.
2. **Given** several accounts, **When** a card has no account set, **Then** it
   asks to choose one in the editor, which lists the accounts by name.
3. **Given** the chosen account is removed, **Then** the card says so.

### Edge Cases

- Entities unavailable (TREK down): cards show "TREK is unavailable" instead
  of stale numbers.
- Entities renamed by the user: cards still find them, because discovery uses
  the entity registry's unique IDs, not entity IDs.
- Users who cannot list the full entity registry: discovery falls back to the
  display registry (platform and translation key).
- Dutch Home Assistant language: all card copy and dates are Dutch.
- Headless install without the frontend: the integration still sets up.

## Requirements _(mandatory)_

### Functional Requirements

- **FR-001**: The integration MUST serve the card bundle itself and add it to
  every dashboard, cache-busted by version and content, with no manual
  resource setup.
- **FR-002**: The bundle MUST define `trek-trip-card`, `trek-bookings-card`,
  `trek-stats-card`, `trek-packing-card`, the shared `trek-card-editor` and
  the `ll-strategy-dashboard-trek` strategy, and register them in
  `window.customCards` and `window.customStrategies`.
- **FR-003**: Cards MUST find entities through the entity registry (platform
  `trek`, unique ID `<entry_id>_<key>`), selected by `device` or `entry`, or
  automatically when there is one account.
- **FR-004**: Cards MUST be read-only: no service calls; reads only through
  `hass.states`, the calendar REST endpoint and the `todo/item/list` command.
- **FR-005**: Cards MUST offer visual editors and stub configurations, use HA
  theme variables for light and dark themes, support the sections grid, and
  ship English and Dutch strings.
- **FR-006**: The strategy MUST build one sections view per account from the
  cards, leaving out sections whose entities are absent.
- **FR-007**: The built bundle MUST be committed in
  `custom_components/trek/www/` so HACS installs work, and CI MUST fail when
  it does not match the sources.
- **FR-008**: Existing entity behaviour and the API layer MUST NOT change.

### Key Entities

- **TREK account**: one config entry with its device and entity IDs by key.
- **Card configuration**: see [contracts/card-v1.md](./contracts/card-v1.md).

## Success Criteria _(mandatory)_

- **SC-001**: Adding the strategy dashboard needs no YAML and no resource.
- **SC-002**: In a real Home Assistant with two TREK entries, all cards show
  the sensor values, the editor opens and the strategy renders, with no
  console errors, in light and dark themes.
- **SC-003**: Every card passes axe accessibility checks and has no
  horizontal overflow at phone (390 px) and tablet (1024 px) widths.
- **SC-004**: The bundle stays under 60 KiB gzip.
- **SC-005**: Python coverage stays at 100%; every card source file has at
  least 95% line coverage.

## Assumptions

- Home Assistant 2026.10 or newer (sections views, heading cards, dashboard
  strategies in the "Add dashboard" dialog).
- Cards are v1 read-only; checking off items stays in the native to-do card.
