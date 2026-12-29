# Card contract v1

What the bundled cards and the `custom:trek` strategy rely on, and what they
offer to dashboards. The backend half is the entity contract in
[`specs/001-trek-integration/contracts/ha-entities.md`](../../001-trek-integration/contracts/ha-entities.md);
this file lists only the parts the cards consume. Changing any of them is a
breaking change for the cards and needs a v2 of this contract.

## Delivery

| Item       | Value                                                                     |
| ---------- | ------------------------------------------------------------------------- |
| File       | `custom_components/trek/www/trek-cards.js` (committed build output)       |
| URL        | `/trek_static/trek-cards.js`, served with long-lived cache headers        |
| Loaded by  | `frontend.add_extra_js_url` with `?v=<version>-<sha256[:12]>` of the file |
| Registered | in `async_setup`, once per Home Assistant start, if `frontend` is loaded  |
| Format     | one ES module, Lit bundled in, no external imports, under 60 KiB gzip     |

The module defines the elements below only once (safe to load twice) and logs
one `console.info` banner with its version. It reads the version from the `v`
query of its own URL (`import.meta.url`), so the committed bundle does not
contain the manifest version and a release bump does not change it.

| Element                      | Purpose                                   |
| ---------------------------- | ----------------------------------------- |
| `trek-trip-card`             | current or next trip hero                 |
| `trek-bookings-card`         | upcoming bookings from the trips calendar |
| `trek-stats-card`            | statistics tiles                          |
| `trek-packing-card`          | packing and to-do progress                |
| `trek-map-card`              | current or next trip on a map             |
| `trek-card-editor`           | shared visual editor                      |
| `ll-strategy-dashboard-trek` | dashboard strategy `custom:trek`          |

`window.customCards` gets the five cards (with `preview: true` and a
documentation URL); `window.customStrategies` gets
`{type: "trek", strategyType: "dashboard"}` with a name and description.

## Entity discovery

1. `config/entity_registry/list` (websocket). Entries with `platform: trek`
   and `unique_id` `<config_entry_id>_<key>` for a known key form one account
   per config entry; its device is the entries' `device_id`. Entries with
   `disabled_by` set are skipped.
2. When that call fails (for example a user without access), the display
   registry `hass.entities` is used: `platform: trek`, `translation_key` as
   the key, grouped by device.
3. The account name is the device's `name_by_user`, else `name`. Accounts are
   sorted by name. The registry listing is cached per `hass.entities` object
   and the accounts per `hass.entities` and `hass.devices` pair; the frontend
   replaces these objects when the entity or device registry changes, and
   cards and the editor then refresh their accounts.

Entity IDs never matter, so renamed entities keep working.

## Consumed keys and attributes

| Key                                                | Used for                                           | State and attributes read                                           |
| -------------------------------------------------- | -------------------------------------------------- | ------------------------------------------------------------------- |
| `trip_status`                                      | trip mode                                          | state `upcoming` means "not travelling yet"                         |
| `current_trip`, `next_trip`                        | trip name                                          | state; `start_date`, `end_date` (ISO dates)                         |
| `current_trip_day`                                 | day X of Y                                         | state; `days_total`                                                 |
| `days_until_next_trip`                             | countdown                                          | state                                                               |
| `last_trip`, `days_since_last_trip`                | "N days since" line without a current or next trip | state (both must have a value)                                      |
| `trip_departure`, `trip_return`                    | facts                                              | state (ISO timestamp)                                               |
| `trip_budget`                                      | facts                                              | state; `unit_of_measurement` (currency)                             |
| `next_reservation`                                 | next booking                                       | state (title); `type`, `start`, `end`, `location`, `status`, `trip` |
| `next_reservation_start`                           | next booking fallback start                        | state                                                               |
| `countries_visited` … `bucket_list`, `total_trips` | stats tiles                                        | state; `unit_of_measurement` (distance)                             |
| `packing_progress`                                 | packing progress                                   | `packed`, `total`                                                   |
| `open_todos`                                       | to-do count fallback                               | state                                                               |
| `trips` (calendar)                                 | bookings                                           | `GET /api/calendars/<entity_id>?start&end` events                   |
| `packing`, `todos` (to-do)                         | open items                                         | websocket `todo/item/list`: `summary`, `status`, `due`              |

Calendar events: `uid` `trip-…` (the trip itself, skipped), `stay-…-in` and
`stay-…-out` (check-in and check-out, summary prefix `Check-in: ` or
`Check-out: ` removed), anything else is a booking whose description holds
`Type: <type>` and `Status: <status>` lines. Unknown types use a generic icon.

An account counts as having the OAuth extras when any of `packing_progress`,
`open_todos`, `packing` or `todos` exists. States `unavailable` and `unknown`
read as missing; when every entity of the card is unavailable, the card shows
"TREK is unavailable".

## Trip map subscription

The map card reads no entities for the map itself. It subscribes with
`hass.connection.subscribeMessage` to
`{"type": "trek/trip_map/subscribe", "entry_id": "<config entry id>"}` of its
account and unsubscribes when it leaves the page or its account changes. Each
event replaces the previous one:

| Field                 | Read as                                                                                                     |
| --------------------- | ----------------------------------------------------------------------------------------------------------- |
| `status`              | `current`, `upcoming`; anything else means no trip                                                          |
| `trip`                | `title`, `start_date`, `end_date`, `url` (only `http` and `https` links are shown)                          |
| `today`               | `day_number` of today on a current trip, else `null`                                                        |
| `days[]`              | `day_number`, `date`, `title`, `places[]` (`name`, `lat`, `lng`, `time`, `end_time`, `category`, `address`) |
| `ideas[]`             | `name`, `lat`, `lng`, `category`, `address`                                                                 |
| `stays[]`             | `name`, `lat`, `lng`, `address`, `start_date`, `end_date`, `check_in`, `check_out`                          |
| `transport[]`         | `title`, `type`, `start`, `end`, `points[]` (`name`, `code`, `lat`, `lng`)                                  |
| `transport_available` | `false` adds a note that transport needs OAuth (when `show_transport` is on)                                |

Items without a valid `lat` and `lng` are left out, and malformed fields read
as missing. A failed subscription (for example an integration without the
command) shows an error in the card.

The map is Home Assistant's internal `ha-map` element. When it is not defined
yet, the card creates Home Assistant's own map card once through
`window.loadCardHelpers()` (never attached) so the frontend loads `ha-map`,
and waits up to 15 seconds for it. The card sets only these `ha-map`
properties: `entities`, `paths` (a line per day and per transport),
`editableLocations` (static, activatable HTML markers) and `themeMode`; it
listens to `editable-location-clicked` and calls `fitBounds(points, {zoom: 15,
pad: 0.1})` once per trip.

The cards make no service calls and no requests other than those above. They
store nothing in browser storage.

## Card configuration

All cards:

| Option   | Type   | Default                        | Notes                                          |
| -------- | ------ | ------------------------------ | ---------------------------------------------- |
| `type`   | string | required                       | `custom:trek-<name>-card`                      |
| `device` | string | only account                   | device ID of the TREK account                  |
| `entry`  | string | only account                   | config entry ID, for accounts without a device |
| `title`  | string | card default (trip card: none) | `""` hides the header                          |

Card specific:

| Card     | Option           | Type     | Default | Range                              |
| -------- | ---------------- | -------- | ------- | ---------------------------------- |
| bookings | `days`           | integer  | 14      | 1–365                              |
| bookings | `max_items`      | integer  | 8       | 1–50                               |
| packing  | `max_items`      | integer  | 5       | 1–50                               |
| map      | `show_ideas`     | boolean  | false   |                                    |
| map      | `show_transport` | boolean  | true    |                                    |
| map      | `theme_mode`     | string   | auto    | `auto`, `light`, `dark`            |
| map      | `entities`       | string[] | none    | entity IDs, for example `person.*` |

Invalid options raise in `setConfig`, so Home Assistant shows its error card.
When neither `device` nor `entry` is set and several accounts exist, the card
asks to choose one; a missing account gives a "no longer exists" message.

Sizing: `getGridOptions()` returns `{columns: 12, min_columns: 6, rows: "auto"}`;
`getCardSize()` returns an estimate per card.

## Strategy configuration

```text
strategy:
  type: custom:trek
  device: <optional device ID>   # limit to one account
  entry: <optional entry ID>
```

Output: one `sections` view per account (path `trek` for a single account,
else `<slug>-<n>`), with these sections:

1. Trip: heading, trip card, bookings card (when the calendar exists).
2. Trip map: heading and map card (`title: ""`).
3. Packing and to-dos: heading and packing card (OAuth extras only).
4. Statistics: heading and stats card.
5. Calendar: heading and the built-in calendar card in `listWeek` view (when
   the calendar exists).

Without accounts it returns one view with a markdown hint.

## Localisation and theming

Strings follow `hass.locale.language` (`nl*` gives Dutch, else English);
numbers and dates use `hass.locale` (number format, 12 or 24 hours, and time
zone `server` or `local`). Colours and type come from HA theme variables
(`--primary-color`, `--rgb-primary-color`, `--primary-text-color`,
`--secondary-text-color`, `--divider-color`, `--warning-color`,
`--ha-card-border-radius` and the `--ha-font-*` scale) on top of `ha-card`,
so light, dark and custom themes apply.
