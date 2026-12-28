# TREK for Home Assistant

A Home Assistant custom integration for [TREK](https://github.com/liketrek/trek),
the self-hosted travel planner. It shows your current and next trip, bookings,
travel statistics, a trips calendar and, when you sign in with OAuth, the trip
budget, packing list and to-dos.

The integration is read-only. It never changes anything in TREK.

## Requirements

- Home Assistant 2026.10 or newer
- TREK 5.3.1 or newer, reachable from Home Assistant
- For OAuth: the MCP add-on enabled in TREK (Admin > Add-ons)

## Installation

### HACS

1. In HACS, open the menu and choose **Custom repositories**.
2. Add `https://github.com/DevSecNinja/home-assistant-trek` with type
   **Integration**.
3. Install **TREK** and restart Home Assistant.

### Manual

Copy `custom_components/trek` into the `custom_components` folder of your
Home Assistant configuration and restart.

## Setup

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

All entities belong to one device per TREK account. "Focus trip" means the
trip you are on, otherwise the next one.

| Entity                                                                                       | Description                                                                                                                                     |
| -------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Trip status                                                                                  | `travelling`, `upcoming` or `none`                                                                                                              |
| Travelling (binary sensor)                                                                   | On while a trip is in progress                                                                                                                  |
| Current trip / Next trip                                                                     | Trip title, dates and currency as attributes                                                                                                    |
| Current trip day                                                                             | Day number of the trip in progress                                                                                                              |
| Days until next trip                                                                         | Whole days until the next trip starts                                                                                                           |
| Departure / Return                                                                           | Start of the first and end of the last transport booking of the focus trip, otherwise midnight of the start date and the day after the end date |
| Next booking / Next booking start                                                            | The next flight, train, restaurant or other booking                                                                                             |
| Trips, Countries visited, Cities visited, Places visited, Days travelled, Distance travelled | Lifetime statistics from TREK                                                                                                                   |
| Bucket list                                                                                  | Number of bucket-list wishes                                                                                                                    |
| Trips (calendar)                                                                             | Every trip as an all-day event, plus bookings and hotel check-in/check-out of the current and next trip                                         |
| Trip budget (OAuth)                                                                          | Budget total of the focus trip in the trip currency                                                                                             |
| Packing progress (OAuth)                                                                     | Percentage of packed items                                                                                                                      |
| Open to-dos (OAuth)                                                                          | Unchecked to-dos of the focus trip                                                                                                              |
| Unread notifications (OAuth)                                                                 | TREK in-app notifications                                                                                                                       |
| Packing list, Trip to-dos (OAuth, to-do lists)                                               | Read-only lists of the focus trip                                                                                                               |

TREK stores booking times without a time zone. They are interpreted in the
Home Assistant time zone.

For a dashboard built from Home Assistant's own cards, see
[docs/dashboard.md](docs/dashboard.md).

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

## Options

**Settings > Devices & services > TREK > Configure**:

- **Update interval**: 5 to 120 minutes (default 15). Each update makes at
  most six requests to TREK, well below its rate limits.
- **Include archived trips** (default off).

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
- Download diagnostics from the integration page when reporting a problem.
  Tokens, keys, e-mail addresses and notes are removed.

## Removal

1. Go to **Settings > Devices & services > TREK**, open the menu of each
   entry and choose **Delete**.
2. Remove the integration in HACS (or delete `custom_components/trek`) and
   restart Home Assistant.
3. Optionally revoke access in TREK: delete the API key or OAuth machine
   client, or revoke the Home Assistant OAuth session in TREK's settings.

## Development

Tools are managed with [mise](https://mise.jdx.dev/).

```sh
mise install
mise run install       # create .venv from uv.lock
mise run check         # tests (current and minimum HA), lint, mypy
mise run e2e           # TREK + Pocket ID + Home Assistant in Docker
```

The design is specified with [Spec Kit](https://github.com/github/spec-kit) in
[`specs/001-trek-integration`](specs/001-trek-integration/spec.md). The
end-to-end suite is described in [`tests/e2e/README.md`](tests/e2e/README.md).

## Disclaimer

This project is not affiliated with or endorsed by the TREK project. TREK is
a trademark of its respective owners.
