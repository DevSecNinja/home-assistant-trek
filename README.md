# TREK for Home Assistant

A Home Assistant custom integration for [TREK](https://github.com/liketrek/trek),
the self-hosted travel planner. It shows your current and next trip, bookings,
travel statistics, a trips calendar and, when you sign in with OAuth, the trip
budget, packing list and to-dos. Its own dashboard cards and a ready-made TREK
dashboard come with it.

The integration is read-only. It never changes anything in TREK.

## Requirements

- Home Assistant 2026.11 or newer
- TREK 5.3.1 or newer, reachable from Home Assistant
- For OAuth: the MCP add-on enabled in TREK (Admin > Add-ons)

## Installation

### HACS

[![Open your Home Assistant instance and open this repository inside HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=DevSecNinja&repository=home-assistant-trek&category=integration)

The button opens the repository in HACS on your own Home Assistant. Install
**TREK** and restart Home Assistant.

Or add it by hand:

1. In HACS, open the menu and choose **Custom repositories**.
2. Add `https://github.com/DevSecNinja/home-assistant-trek` with type
   **Integration**.
3. Install **TREK** and restart Home Assistant.

### Manual

Copy `custom_components/trek` into the `custom_components` folder of your
Home Assistant configuration and restart.

## Setup

[![Open your Home Assistant instance and start setting up TREK.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=trek)

Go to **Settings > Devices & services > Add integration > TREK**, enter the
address of your TREK server and pick how to sign in.

| Method                        | Data                                                                                                             | When to use                                                                                                                                             |
| ----------------------------- | ---------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Sign in with TREK (OAuth)** | Trips, bookings, stays, statistics, bucket list, calendar, budget, packing list, to-dos and unread notifications | Recommended. Works with any login TREK supports, including single sign-on through Pocket ID or another OIDC provider.                                   |
| **API key**                   | Trips, bookings, stays, statistics, bucket list, calendar                                                        | Simplest. Create a key in TREK under **Settings > Integrations > API keys** with at least the `trips` and `stats` scopes (all read scopes recommended). |
| **OAuth machine client**      | Same as OAuth                                                                                                    | Unattended setups. Create an OAuth client in TREK with the read scopes and enter its client ID and secret.                                              |

> [!NOTE]
> TREK's API keys cannot read budgets, packing lists, to-dos or notifications.
> With an API key the trip budget, packing progress, open to-dos and unread
> notifications sensors and both to-do lists are not created. Sign in with
> TREK (OAuth) to get them.

### OAuth and single sign-on (Pocket ID)

Home Assistant registers itself with TREK automatically (dynamic client
registration) and sends you to TREK's consent page. If TREK uses Pocket ID
or another OIDC provider for login, you sign in there as usual. Home
Assistant only ever receives a TREK token with read scopes; it never talks
to Pocket ID directly.

TREK only accepts redirect addresses that use HTTPS or a loopback address.
This works out of the box when the **My Home Assistant** integration is
loaded (it is part of `default_config`). Without it, open Home Assistant
through HTTPS when you add the integration, or use an API key or machine
client instead.

TREK rotates refresh tokens on every use. Do not copy a TREK OAuth entry
between Home Assistant instances: both would use the same token and TREK
revokes the grant. Add the integration separately on each instance instead.

## Entities

All entities belong to one device per TREK account, except the trip map
points. "Focus trip" means the trip you are on, otherwise the next one.

| Entity                                                                                           | Description                                                                                                                                     |
| ------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Trip status                                                                                      | `travelling`, `upcoming` or `none`                                                                                                              |
| Travelling (binary sensor)                                                                       | On while a trip is in progress                                                                                                                  |
| Current trip / Next trip                                                                         | Trip title, dates and currency as attributes; the next trip also has its departure and packing progress                                         |
| Current trip day                                                                                 | Day number of the trip in progress                                                                                                              |
| Days until next trip                                                                             | Whole days until the next trip starts                                                                                                           |
| Last trip / Days since last trip                                                                 | The trip that ended most recently, with its dates, currency and countries as attributes, and the whole days since it ended                      |
| Departure / Return                                                                               | Start of the first and end of the last transport booking of the focus trip, otherwise midnight of the start date and the day after the end date |
| Next booking / Next booking start                                                                | The next flight, train, restaurant or other booking                                                                                             |
| Trips, Countries visited, Cities visited\*, Places visited\*, Days travelled, Distance travelled | Lifetime statistics from TREK                                                                                                                   |
| Bucket list                                                                                      | Number of bucket-list wishes                                                                                                                    |
| Trips (calendar)                                                                                 | Every trip as an all-day event, plus bookings and hotel check-in/check-out of the current and next trip                                         |
| Trip budget (OAuth)                                                                              | Budget total of the focus trip in the trip currency                                                                                             |
| Packing progress (OAuth)                                                                         | Percentage of packed items                                                                                                                      |
| Open to-dos (OAuth)                                                                              | Unchecked to-dos of the focus trip                                                                                                              |
| Unread notifications\* (OAuth)                                                                   | TREK in-app notifications                                                                                                                       |
| Packing list, Trip to-dos (OAuth, to-do lists)                                                   | Read-only lists of the focus trip                                                                                                               |
| Trip map points (geo location)                                                                   | Places, stays and (OAuth) airports and stations of the focus trip for the map card; no device, see [Trip map](docs/dashboard.md#trip-map)       |

\* Disabled by default, because few people need them. To enable one, open the
TREK device under **Settings > Devices & services > TREK**, select
**entities not shown**, pick the entity, open its settings and turn on
**Enabled**. Home Assistant reloads the integration about 30 seconds later.
From then on the entity has a state and the TREK cards and dashboard show it.

The `countries` attribute of the last trip lists ISO country codes, most
visited first, from TREK's statistics. Only API-key entries have it, because
the OAuth connection does not report them per trip. TREK counts a trip as
the last one as soon as it starts, so while you are on a trip the two differ.
The attribute appears only when TREK and the integration mean the same trip
(same title and dates).

TREK stores booking times without a time zone. They are interpreted in the
Home Assistant time zone.

In the calendar, a booking has the description `Type: <type>` (for example
`Type: flight`) with `Status: <status>` on a second line when TREK knows it.
Stays appear as `Check-in: <name>` and `Check-out: <name>` without a
description, as all-day events when TREK has no time. The
[blueprints](#automation-blueprints) rely on this format and on the attributes
of the next trip sensor, and so can your own automations: a change to either
is announced as a breaking change in the release notes.

For dashboards, see [Cards and dashboard](#cards-and-dashboard).

### Automation example

```yaml
automation:
  - alias: Eco mode while travelling
    triggers:
      - trigger: state
        entity_id: binary_sensor.trek_ssouser_travelling
        to: "on"
    actions:
      - action: climate.set_preset_mode
        target:
          entity_id: climate.living_room
        data:
          preset_mode: eco
```

## Automation blueprints

The integration comes with automation blueprints that send a notification to a
phone with the Home Assistant Companion app: before every flight in the TREK
calendar, the evening before a trip to pack, and before a hotel check-out.

| Blueprint                                      | Default                                                                                            | Import                                                                                                                                                                                                                                                                                                              |
| ---------------------------------------------- | -------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Flight departure reminder**                  | 3 hours before departure, for example to leave for the airport                                     | [![Import the blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDevSecNinja%2Fhome-assistant-trek%2Fblob%2Fmain%2Fcustom_components%2Ftrek%2Fblueprints%2Fflight_departure_reminder.yaml)      |
| **Flight check-in reminder**                   | 24 hours before departure, when online check-in usually opens: check in and change your seat       | [![Import the blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDevSecNinja%2Fhome-assistant-trek%2Fblob%2Fmain%2Fcustom_components%2Ftrek%2Fblueprints%2Fflight_check_in_reminder.yaml)       |
| **Seat selection reminder for status members** | 72 hours before departure, for frequent flyers whose status opens seat selection or check-in early | [![Import the blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDevSecNinja%2Fhome-assistant-trek%2Fblob%2Fmain%2Fcustom_components%2Ftrek%2Fblueprints%2Fflight_seat_selection_reminder.yaml) |
| **Packing reminder**                           | 19:00 the evening before a trip departs, with the number of unchecked packing items                | [![Import the blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDevSecNinja%2Fhome-assistant-trek%2Fblob%2Fmain%2Fcustom_components%2Ftrek%2Fblueprints%2Fpacking_reminder.yaml)               |
| **Hotel check-out reminder**                   | 1 hour before check-out, or 19:00 the day before when TREK has no check-out time                   | [![Import the blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDevSecNinja%2Fhome-assistant-trek%2Fblob%2Fmain%2Fcustom_components%2Ftrek%2Fblueprints%2Fhotel_check_out_reminder.yaml)       |

When the automation integration is loaded, TREK copies these blueprints to
`blueprints/automation/trek/` when you add the integration and at every start.
It only adds missing files, so your edits are kept, and a blueprint you delete
comes back on the next start. Automations that use it are reloaded then, so
they work again without another restart. The import buttons add the same
blueprint from GitHub instead.

To use one, go to **Settings > Automations & scenes > Blueprints**, pick the
blueprint and choose:

- the TREK calendar and the phone to notify;
- how long before departure (or check-out) to notify. Pick a time or type
  your own, for example `-30:00:00` for an airline whose check-in opens 30
  hours ahead;
- optionally your own title and message, a link to open when you tap the
  notification (such as the airline's check-in page) and extra actions.

Title and message can use `{{ flight }}` (the booking title, such as
`KL1691 AMS to LIS`), `{{ route }}`, `{{ departure }}` (time),
`{{ departure_date }}` and `{{ hours_left }}`. Flights come from the
current and the next trip, like the other booking entities. A flight is a TREK
booking of type **Flight**; the reminder fires at the chosen time before its
start time. Connecting and return flights are included and cancelled flights
are skipped.

The **packing reminder** uses the next trip sensor instead of the calendar.
Choose the time to notify (19:00 by default). It fires when the next trip
starts tomorrow, also when you are still on another trip, and not on other
days. The packing count needs OAuth, because API keys cannot read packing
lists. Title and message can use `{{ trip }}`, `{{ departure }}` (time, empty
when TREK knows no departure time), `{{ departure_date }}`, `{{ open_items }}`
and `{{ packing }}` (for example `2 packing items are still unchecked.`).

The **hotel check-out reminder** uses the check-out events of the stays in the
TREK calendar and works like the flight reminders, 1 hour before check-out by
default. Check-ins and bookings are skipped. When TREK has no check-out time
for a stay, it reminds you at 19:00 the day before to check your booking
instead, with its own title and message. You can change that time or turn it
off under **Check-outs without a time**. Title and message can use
`{{ hotel }}`, `{{ address }}`, `{{ check_out }}` (time, empty without one) and
`{{ check_out_date }}`.

## Cards and dashboard

The integration brings its own dashboard cards. They load automatically, with
no resource to add and no second HACS download.

- **Ready-made dashboard**: **Settings > Dashboards > Add dashboard > TREK**
  gives one view per TREK account with the trip, bookings, a map of the trip,
  packing and to-dos, statistics and calendar.
- **Cards**: **Edit > Add card**, search for "TREK": trip, upcoming bookings,
  travel statistics, and packing and to-dos. Each has a visual editor; with
  several TREK accounts you pick one there.

The cards are read-only, follow your theme (light and dark) and language
(English and Dutch), and find their entities through the TREK device. Options,
YAML and a dashboard built only from Home Assistant's own cards are in
[docs/dashboard.md](docs/dashboard.md).

![TREK dashboard](specs/002-trek-cards/evidence/ha-strategy-light.png)

## Options

**Settings > Devices & services > TREK > Configure**:

- **Update interval**: 5 to 120 minutes (default 15). Each update makes at
  most six requests to TREK, well below its rate limits.
- **Include archived trips** (default off).
- **Show unplanned places on the map** (default off): adds the trip's ideas
  to the [trip map](docs/dashboard.md#trip-map). TREK only returns them to
  API keys.

**Reconfigure** offers **Change server address** and **Sign in again**. Sign
in again to grant other permissions, for example after a new version asks for
an extra scope: OAuth opens TREK's consent page again, the other methods ask
for a new API key or client. For OAuth, Home Assistant registers a new client
with TREK each time, because TREK skips the consent page for a client that
already has your consent. The old sign-in keeps working until the new one
succeeds; then Home Assistant revokes it. The old client stays listed in TREK,
which cannot remove it on its own. Home Assistant also asks you to re-authenticate
when the credentials stop working.

## Troubleshooting

- **Setup cannot reach TREK**: Home Assistant itself must reach the address,
  not just your browser. Setup says what went wrong:
  - **Could not resolve the host name**: the Home Assistant host cannot look
    up the name, for example because the record exists only on a local DNS
    server the host does not use. Point the host at that DNS server, or
    enter an address it can resolve.
  - **Could not verify the TLS certificate**: the certificate is
    self-signed, expired or issued by a private CA. Untick **Verify SSL
    certificate**, or fix the certificate.
  - **TREK did not answer in time** or **Failed to connect to TREK**: a
    firewall, VLAN or missing NAT loopback blocks the route from Home
    Assistant to the server or reverse proxy.
  - **The server answered with HTTP 502** (or another 5xx): the reverse
    proxy answered but could not reach TREK.
  - **TREK is limiting requests**: wait a few minutes and try again.
- **This address does not point to a TREK server**: check the address; it
  must be the TREK web address without a path.
- **The credentials lack a required permission**: create a new API key with
  the read scopes.
- **Some sensors are missing, or a repair says permissions are missing**: the
  credentials do not have every read scope, for example because a scope was
  unticked on TREK's consent page. Home Assistant lists the missing scopes, with
  what each one is for, during setup and as a repair under **Settings >
  System > Repairs**. Entities that depend only on a missing scope are not
  created; the calendar keeps working without the affected bookings or stays.
  Use the repair or **Reconfigure > Sign in again** and allow every scope.
  For an API key or machine client, create a new one with the read scopes
  (`trips`, `days`, `places`, `reservations`, `accommodations`,
  `bucket-list`, `stats` for API keys) and enter it there.
- **The TREK MCP add-on is disabled**: an administrator can enable it under
  Admin > Add-ons. OAuth sign-in needs it.
- **TREK rejected the redirect address**: see
  [OAuth and single sign-on](#oauth-and-single-sign-on-pocket-id).
- **TREK cards or the TREK dashboard are missing**: restart Home Assistant
  after installing or updating, then reload the browser. The browser console
  shows a `TREK-CARDS` line with the version when the cards are loaded.
- Download diagnostics from the integration page when reporting a problem.
  Tokens, keys, e-mail addresses and notes are removed.

## Removal

1. Go to **Settings > Devices & services > TREK**, open the menu of each
   entry and choose **Delete**.
2. Remove the integration in HACS (or delete `custom_components/trek`) and
   restart Home Assistant. Dashboards that use TREK cards or the TREK
   dashboard then show an error; delete them or their TREK cards.
3. Delete the TREK automations and the `blueprints/automation/trek` folder if
   you don't want them anymore.
4. Optionally revoke access in TREK: delete the API key or OAuth machine
   client, or revoke the Home Assistant OAuth session in TREK's settings.

## Development

Tools are managed with [mise](https://mise.jdx.dev/).

```sh
mise install
mise run install       # create .venv from uv.lock
mise run check         # tests (current and minimum HA), lint, mypy
mise run e2e           # TREK + Pocket ID + Home Assistant in Docker
mise run frontend-install && mise run frontend-build   # the cards (frontend/)
```

The backend tests use Home Assistant's own
[`pytest-homeassistant`](https://pypi.org/project/pytest-homeassistant/), whose
releases pin the matching Home Assistant version. `mise run test` uses the
current release from the `dev` group. `mise run test-minimum` uses the
`minimum` group, whose pin must equal the minimum in `hacs.json` and only moves
when the supported floor does.

The cards live in [`frontend/`](frontend) (Lit, TypeScript, Vite). The build
writes `custom_components/trek/www/trek-cards.js`, which is committed because
HACS installs the repository as is; CI fails when it does not match the
sources. Card tasks: `frontend-check`, `frontend-test` and `frontend-browser`
(Playwright, headless Chromium).

The design is specified with [Spec Kit](https://github.com/github/spec-kit) in
[`specs/001-trek-integration`](specs/001-trek-integration/spec.md) and the
cards in [`specs/002-trek-cards`](specs/002-trek-cards/spec.md). The
end-to-end suite is described in [`tests/e2e/README.md`](tests/e2e/README.md).

## Disclaimer

This project is not affiliated with or endorsed by the TREK project. TREK is
a trademark of its respective owners.

The brand images in [`custom_components/trek/brand`](custom_components/trek/brand)
are rendered from the official SVGs in [liketrek/trek](https://github.com/liketrek/trek)
v5.3.1 (AGPL-3.0); the TREK name and logo belong to the TREK project and are
used only to identify the integration.
