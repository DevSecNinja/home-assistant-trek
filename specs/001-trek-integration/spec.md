# Feature Specification: TREK integration for Home Assistant

**Feature Branch**: `001-trek-integration`
**Created**: 2026-12-28
**Status**: Draft
**Input**: User description: "Develop an integration between Home Assistant and TREK
(https://github.com/liketrek/trek). Make it rock solid by downloading both
containers and end-to-end testing the integration. I expect useful sensors,
widgets, etc. Auth must be possible via a token but preferably also with OAuth.
Integrate with Pocket ID if possible."

## User Scenarios & Testing _(mandatory)_

### User Story 1 - Connect with an API key and see my travel at a glance (Priority: P1)

A Home Assistant user who self-hosts TREK adds the integration from the UI,
enters the TREK address and an integration API key created in TREK, and gets a
"TREK" device whose sensors show the current trip, the next trip with a
countdown, and lifetime travel statistics.

**Why this priority**: It is the smallest slice that delivers value, works
with every TREK installation and every login method, and underpins all other
stories.

**Independent Test**: Configure the integration against a TREK instance that
holds one past, one current and one upcoming trip using only an API key; the
device and its sensors appear with correct values.

**Acceptance Scenarios**:

1. **Given** a reachable TREK instance and a valid API key, **When** the user
   submits the address and key, **Then** the entry is created, titled with the
   TREK account, and sensors for current trip, next trip, days until next
   trip, trip count, countries, cities, places, days travelled and distance
   travelled are available within one refresh.
2. **Given** an invalid key, **When** the user submits it, **Then** the form
   shows "invalid authentication" and no entry is created.
3. **Given** an unreachable address or a server that is not TREK, **When** the
   user submits it, **Then** the form shows "cannot connect" or "not a TREK
   server" respectively.
4. **Given** a key that lacks the trips or stats permission, **When** the user
   submits it, **Then** the form names the missing permissions.
5. **Given** an existing entry for the same TREK account, **When** the user
   adds it again, **Then** the flow aborts as already configured.

---

### User Story 2 - Automate on travel status (Priority: P1)

The user builds automations such as "switch the house to away mode while I'm
travelling" or "remind me to pack two days before departure".

**Why this priority**: Automation triggers are the main reason to bring travel
data into Home Assistant.

**Independent Test**: With trips on known dates, check the "travelling"
indicator and the departure/return timestamps flip at the expected moments.

**Acceptance Scenarios**:

1. **Given** a trip whose dates include today, **When** data refreshes,
   **Then** the "travelling" indicator is on and the current-trip sensor shows
   the trip title and which day of the trip it is.
2. **Given** no current trip, **Then** the indicator is off and the trip status
   reports "no trip" as a distinct state, not "unknown".
3. **Given** an upcoming trip, **Then** "next departure" and "next return"
   are timestamps usable in time triggers, and "days until next trip" is a
   whole number.
4. **Given** the next trip contains a flight or other timed booking, **Then**
   a "next reservation" sensor shows its title, type and start time.

---

### User Story 3 - Trips and bookings on the Home Assistant calendar (Priority: P2)

The user opens the Home Assistant calendar (or a calendar card on a
dashboard) and sees each trip as a multi-day event and each timed booking
(flight, train, hotel check-in and check-out, restaurant) as its own event.

**Why this priority**: The calendar is the most natural dashboard widget for
travel data and drives calendar-based automations.

**Independent Test**: Query the calendar for a date range covering the test
trips and compare events with the trips and bookings in TREK.

**Acceptance Scenarios**:

1. **Given** trips with start and end dates, **When** the calendar is queried,
   **Then** each trip appears as an all-day event spanning its dates.
2. **Given** a booking with a time, **Then** it appears as a timed event in
   the Home Assistant time zone, with location and booking type in the
   description.
3. **Given** archived trips, **Then** they are excluded by default.

---

### User Story 4 - Sign in with OAuth, including Pocket ID single sign-on (Priority: P2)

A user whose TREK login goes through an identity provider such as Pocket ID
does not want to handle API keys. They choose "Sign in with TREK", are sent to
TREK's login and consent pages (which hand off to Pocket ID), approve
read-only access, and come back to Home Assistant with the integration set up.

**Why this priority**: The request explicitly prefers OAuth and Pocket ID.
OAuth also unlocks richer data that API keys cannot read (Story 5).

**Independent Test**: In an environment where TREK uses Pocket ID for login,
complete the OAuth flow from Home Assistant and verify the entry works and
keeps working after the access token expires.

**Acceptance Scenarios**:

1. **Given** TREK with OAuth enabled, **When** the user chooses OAuth and
   approves the consent screen, **Then** the entry is created without the user
   registering an application or copying secrets by hand.
2. **Given** TREK logins are delegated to Pocket ID, **When** the user signs
   in during the flow, **Then** the Pocket ID login is used transparently and
   setup completes.
3. **Given** an access token that has expired, **When** data refreshes,
   **Then** the integration renews access silently.
4. **Given** access was revoked or the renewal period lapsed, **Then** the
   integration asks the user to sign in again through a repair notification
   and keeps the entities without data until they do.
5. **Given** a TREK administrator who prefers not to use a browser login, **When**
   they provide an OAuth machine client ID and secret instead, **Then** the
   integration works unattended with those credentials.

---

### User Story 5 - Budget, packing and to-dos for the upcoming trip (Priority: P3)

A user connected through OAuth sees the budget total of the current or next
trip, packing progress as a percentage, and the open to-dos. Packing and to-do
lists appear as Home Assistant to-do lists usable in the to-do card.

**Why this priority**: High value for the "trip is coming up" moment, but it
depends on OAuth (Story 4) and on optional TREK add-ons.

**Independent Test**: With a next trip holding budget, packing and to-do items,
check the sensors and to-do lists match TREK.

**Acceptance Scenarios**:

1. **Given** budget items in more than one currency, **Then** the budget sensor
   reports the total in the trip currency and flags items TREK could not
   convert.
2. **Given** 6 of 10 packing items checked, **Then** packing progress is 60%
   and the packing to-do list shows 4 open and 6 completed items.
3. **Given** the packing add-on is disabled in TREK or the entry uses an API
   key, **Then** these entities are not created, and the reason is visible in
   diagnostics rather than as an error.

---

### User Story 6 - Ready-made dashboard (Priority: P3)

The user copies a documented dashboard example that combines the calendar, the
current and next trip, countdown, packing progress and statistics, using only
built-in Home Assistant cards.

**Why this priority**: Satisfies the "widgets" expectation without new
frontend code to maintain.

**Independent Test**: Paste the example into a fresh dashboard on a configured
instance and confirm every card renders without errors.

**Acceptance Scenarios**:

1. **Given** a configured entry, **When** the example dashboard is added,
   **Then** every card renders and shows data.

---

### User Story 7 - Maintain the connection (Priority: P2)

The user changes the TREK address, rotates the API key, adjusts how often data
refreshes, and downloads diagnostics for a bug report without leaking secrets.

**Independent Test**: Reconfigure, reauthenticate, change options and download
diagnostics on a configured entry.

**Acceptance Scenarios**:

1. **Given** a rejected API key, **Then** a reauthentication flow asks only for
   a new key and the entry recovers without being removed.
2. **Given** a new TREK address for the same account, **When** the user
   reconfigures, **Then** the entry keeps its entities and history.
3. **Given** a downloaded diagnostics file, **Then** it contains no tokens,
   secrets, addresses with embedded secrets, or personal trip notes.

### Edge Cases

- TREK is temporarily down or rate-limits: entities become unavailable after
  the refresh fails, the integration backs off, and they recover without user
  action.
- Several trips overlap today: the current trip is the one that started most
  recently; the others still appear on the calendar.
- Trips without dates: excluded from current/next calculations and the
  calendar, still counted in statistics.
- A trip ends today: it remains current until the end of the day in the Home
  Assistant time zone.
- Booking times have no time zone in TREK: they are interpreted in the Home
  Assistant time zone and documented as such.
- An account with no trips at all: all sensors report a valid "no trip" or
  zero state.
- TREK upgrades add fields: unknown fields are ignored without errors.
- A TREK version older than the supported minimum: setup fails with a clear
  "unsupported TREK version" message.
- The same TREK account added twice with OAuth, or the same API key added
  twice: rejected as already configured. TREK API keys do not reveal which
  account they belong to, so one account connected once by key and once by
  OAuth cannot be detected; the documentation advises against it.

## Requirements _(mandatory)_

### Functional Requirements

- **FR-001**: Users MUST be able to add the integration from the Home Assistant
  UI with a TREK address plus an integration API key.
- **FR-002**: Users MUST be able to add the integration with OAuth by signing
  in through TREK's own authorization server, without manually registering an
  application; any identity provider configured in TREK (for example Pocket ID)
  MUST work through that sign-in.
- **FR-003**: Users MUST be able to add the integration with OAuth machine
  client credentials for unattended setups.
- **FR-004**: The integration MUST request read-only access only.
- **FR-005**: The integration MUST validate credentials and connectivity during
  setup and report invalid authentication, missing permissions, connection
  failures, non-TREK servers and unsupported versions as distinct errors.
- **FR-006**: The integration MUST prevent duplicate entries for the same TREK
  account (OAuth) or the same API key on the same server.
- **FR-007**: The integration MUST provide sensors for: current trip, current
  trip day, next trip, days until next trip, next departure, next return, next
  reservation, total trips, countries, cities, places, days travelled, distance
  travelled and bucket-list size.
- **FR-008**: The integration MUST provide a "travelling" on/off indicator.
- **FR-009**: The integration MUST provide a calendar with trips as all-day
  events and timed bookings and accommodation check-in/out as timed events.
- **FR-010**: With OAuth, the integration MUST additionally provide: budget
  total and packing progress for the focus trip (current, otherwise next), open
  to-do count, unread notification count, and read-only to-do lists for the
  focus trip's packing list and to-dos, when the corresponding TREK features
  are enabled.
- **FR-011**: All entities of one entry MUST be refreshed together with one
  bounded set of requests per refresh. The default refresh interval is 15
  minutes and users MAY choose between 5 and 120 minutes.
- **FR-012**: The integration MUST stay below TREK's published rate limits,
  honour rate-limit responses and back off on repeated failures.
- **FR-013**: The integration MUST renew OAuth access automatically and start a
  reauthentication flow when credentials are rejected.
- **FR-014**: Users MUST be able to reconfigure the address and change options
  without removing the entry.
- **FR-015**: Diagnostics MUST redact tokens, secrets, client identifiers,
  e-mail addresses and free-text notes.
- **FR-016**: Large lists (itinerary, bookings, packing items) MUST NOT be
  stored in recorded state attributes.
- **FR-017**: All user-facing text MUST be translatable; English MUST be
  provided and Dutch SHOULD be provided.
- **FR-018**: The project MUST include a documented dashboard example built
  from standard Home Assistant cards.
- **FR-019**: The project MUST include a repeatable end-to-end test that runs
  real TREK, Pocket ID and Home Assistant instances and covers API-key setup,
  OAuth setup through Pocket ID, entity values against seeded data, and
  reauthentication.
- **FR-020**: The integration MUST be installable through HACS.

### Key Entities

- **TREK account**: one configured connection (server address + credentials);
  represented as one device that owns all entities.
- **Trip**: title, start and end dates, currency, archived flag; classified as
  past, current or upcoming relative to today.
- **Focus trip**: the current trip if any, otherwise the next upcoming trip;
  the subject of trip-specific sensors and lists.
- **Booking (reservation)**: type (flight, train, hotel, restaurant, …), title,
  location, start and end time, status; belongs to a trip.
- **Accommodation**: stay with check-in and check-out; belongs to a trip.
- **Travel statistics**: lifetime totals of trips, countries, cities, places,
  days and distance.
- **Budget**: per-trip total in the trip currency, plus unconverted items.
- **Packing item / to-do**: name, checked state; belongs to a trip.

## Success Criteria _(mandatory)_

### Measurable Outcomes

- **SC-001**: A user with an API key completes setup in under 2 minutes, in at
  most 2 form steps.
- **SC-002**: A user with Pocket ID single sign-on completes OAuth setup in
  under 3 minutes without copying any secret.
- **SC-003**: Every sensor value in the end-to-end test matches the seeded
  TREK data, with no failures across 3 consecutive runs.
- **SC-004**: With default settings, one entry uses fewer than 2% of TREK's
  per-minute request allowance on average.
- **SC-005**: After a 1-hour TREK outage, entities recover within one refresh
  interval of TREK returning, without user action.
- **SC-006**: OAuth-connected entries keep working for at least 7 days of
  unattended running, spanning many access-token expiries.
- **SC-007**: Diagnostics files from the end-to-end environment contain none of
  the seeded secrets or personal notes.

## Assumptions

- Users run TREK 5.3.1 or newer, which provides the stable read-only public
  API and the OAuth authorization server; older versions are unsupported.
- Defaults chosen pending maintainer confirmation (reversible): the first
  release is read-only (no ticking packing items from Home Assistant); a custom
  Lovelace card is out of scope and dashboards use built-in cards; trip-specific
  entities follow the single focus trip instead of creating a device per trip.
- API keys cover trips, itineraries, bookings, statistics and bucket list.
  Budget, packing, to-dos and notifications are only reachable through TREK's
  AI-assistant (MCP) interface, which requires OAuth and the MCP add-on.
- Pocket ID support is achieved through TREK's own single sign-on; Home
  Assistant does not talk to Pocket ID directly.
- Booking times without a time zone are local to the Home Assistant instance.
- The end-to-end suite runs locally with Docker; running it in CI is a follow-up.
