# Exposed contract: Home Assistant entities

One config entry = one device (`DeviceEntryType.SERVICE`, name `TREK
<username or host>`, manufacturer `TREK`, `configuration_url` = TREK URL).
All entities use `has_entity_name = True`, a `translation_key` equal to the
key below, and unique ID `<entry_id>_<key>`. Data comes from
`TrekSnapshot` (`custom_components/trek/data.py`).

"Extras" entities exist only when `client.supports_extras` (OAuth) **and**
the data is not `None` at first refresh; otherwise they are not created.

Entities marked "disabled by default" have
`entity_registry_enabled_default=False` on their description. They are
registered with `disabled_by` set to `integration` and have no state until the
user enables them in the entity settings. Home Assistant then reloads the
entry. The flag only applies when an entity is first registered, so existing
installs keep their current setting.

## Sensors

| Key                                                 | English name         | State                                                 | Device class / unit / state class | Attributes (recorder-excluded unless noted)                                                     |
| --------------------------------------------------- | -------------------- | ----------------------------------------------------- | --------------------------------- | ----------------------------------------------------------------------------------------------- |
| `trip_status`                                       | Trip status          | `travelling` / `upcoming` / `none`                    | ENUM                              | none                                                                                            |
| `current_trip`                                      | Current trip         | trip title, `None` if no current trip                 | none                              | `trip_id`, `start_date`, `end_date`, `currency`                                                 |
| `current_trip_day`                                  | Current trip day     | day number (1-based), `None` if none                  | none, unit none, MEASUREMENT      | `days_total`                                                                                    |
| `next_trip`                                         | Next trip            | title of the upcoming trip                            | none                              | `trip_id`, `start_date`, `end_date`, `currency`, `departure`, `packing_packed`, `packing_total` |
| `days_until_next_trip`                              | Days until next trip | whole days from today                                 | DURATION, `d`                     | none                                                                                            |
| `last_trip`                                         | Last trip            | title of the most recently ended trip, `None` if none | none                              | `trip_id`, `start_date`, `end_date`, `currency`, `countries` (when known)                       |
| `days_since_last_trip`                              | Days since last trip | whole days since its end date                         | DURATION, `d`                     | none                                                                                            |
| `trip_departure`                                    | Departure            | aware datetime of focus trip departure                | TIMESTAMP                         | `trip_id`                                                                                       |
| `trip_return`                                       | Return               | aware datetime of focus trip return                   | TIMESTAMP                         | `trip_id`                                                                                       |
| `next_reservation`                                  | Next booking         | title                                                 | none                              | `type`, `start`, `end`, `location`, `status`, `trip`                                            |
| `next_reservation_start`                            | Next booking start   | aware datetime                                        | TIMESTAMP                         | none                                                                                            |
| `total_trips`                                       | Trips                | int                                                   | MEASUREMENT                       | none                                                                                            |
| `countries_visited`                                 | Countries visited    | int                                                   | MEASUREMENT                       | none                                                                                            |
| `cities_visited` (disabled by default)              | Cities visited       | int                                                   | MEASUREMENT                       | none                                                                                            |
| `places_visited` (disabled by default)              | Places visited       | int                                                   | MEASUREMENT                       | none                                                                                            |
| `days_travelled`                                    | Days travelled       | int                                                   | DURATION, `d`, TOTAL              | none                                                                                            |
| `distance_travelled`                                | Distance travelled   | float                                                 | DISTANCE, `km`, TOTAL             | none                                                                                            |
| `bucket_list`                                       | Bucket list          | count                                                 | MEASUREMENT                       | `items` (names, max 50, recorder-excluded)                                                      |
| `trip_budget` (extra)                               | Trip budget          | focus trip total                                      | MONETARY, unit = trip currency    | `by_category`, `unconverted_items`                                                              |
| `packing_progress` (extra)                          | Packing progress     | % checked, 0 decimals                                 | unit `%`, MEASUREMENT             | `packed`, `total`                                                                               |
| `open_todos` (extra)                                | Open to-dos          | count unchecked                                       | MEASUREMENT                       | none                                                                                            |
| `unread_notifications` (extra, disabled by default) | Unread notifications | count                                                 | MEASUREMENT                       | none                                                                                            |

The last trip is the trip with the latest end date before today (ties go to
the latest start date, then the highest trip ID), taken from the trip list
like the current and next trip: trips without both dates are ignored, and
archived trips only count with the "include archived trips" option. It needs
no extra request, so it works with every credential type, and its day counters
change with the refresh right after local midnight.

`countries` (ISO codes, most visited first, empty when none of the trip's
places has a country) comes from `last_trip.countries` of the `/stats`
response the API-key connection already fetches. TREK's last trip is the started
trip with the latest end date, which can still be under way, and has no ID,
so the countries are used only when its title, start date and end date equal
those of the last trip. The attribute is left out when they differ, without
the `stats` scope, and on OAuth: MCP has no per-trip country list
(`get_atlas_stats.lastTrip` names one country, and the per-country `lastVisit`
dates mix in other trips).

Stats and bucket-list sensors are created only when the respective data was
available at first refresh (an API key without the scope does not create them).

`trip_budget` has no state class: its unit follows the focus trip's currency,
and long-term statistics cannot combine different currencies.

## Missing scopes

Entities fed only by a scope the credentials lack are not created, so they
never show a misleading `unknown`. The map is `FEATURE_ENTITIES` in
[`scopes.py`](../../../custom_components/trek/scopes.py):

| Missing scope (OAuth / API key)      | Feature            | Entities not created                         | Partly affected                                    |
| ------------------------------------ | ------------------ | -------------------------------------------- | -------------------------------------------------- |
| `reservations:read` / `reservations` | bookings           | `next_reservation`, `next_reservation_start` | calendar (no bookings), departure and return times |
| none / `accommodations`              | stays              | none                                         | calendar (no stays)                                |
| `atlas:read`                         | stats, bucket list | the six statistics sensors, `bucket_list`    |                                                    |
| none / `bucket-list`                 | bucket list        | `bucket_list`                                |                                                    |
| `budget:read`                        | budget             | `trip_budget`                                |                                                    |
| `packing:read`                       | packing            | `packing_progress`, to-do list `packing`     |                                                    |
| `todos:read`                         | to-dos             | `open_todos`, to-do list `todos`             |                                                    |
| `notifications:read`                 | notifications      | `unread_notifications`                       |                                                    |
| `places:read`, any unknown scope     | other              | none                                         |                                                    |

The coordinator does not call TREK for blocked data and does not list it in
`unavailable_features`. `TrekSnapshot.granted_scopes`, `missing_scopes` and
`blocked_features` record the result, and diagnostics include them.

### Repair issue

While optional scopes are missing, the entry has a fixable warning issue
`missing_scopes_<entry_id>` (translation key `missing_scopes`, placeholders
`title`, `scopes`, data `{entry_id, missing}` with the scopes space separated).
Placeholders are not translated for the viewer, so the fix flow steps explain
each optional scope in their own text instead of a placeholder. It is created or
updated when the missing scopes change at a refresh, deleted when they are
complete again and on unload or removal of the entry. Because the requested
OAuth scopes are read from `OAUTH_SCOPES` at runtime, a scope added in a later
version shows up as missing on existing entries.

The fix flow shows one step per credential type (`oauth`, `api_key`,
`client_credentials`) explaining what to do, then starts a reauth flow with
data `{reauth_reason: missing_scopes, missing_scopes: [...]}`, which opens the
`reauth_scopes_<auth_kind>` step (see [ha-config-flow](ha-config-flow.md)).

## Binary sensor

| Key          | Name       | On when                |
| ------------ | ---------- | ---------------------- |
| `travelling` | Travelling | `status == travelling` |

## Calendar

| Key     | Name  | Events                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ------- | ----- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `trips` | Trips | Every listed trip with dates: all-day, `start_date` to `end_date + 1 day` (exclusive), summary = title, description = trip description. For the current and upcoming trip: each timed reservation (summary `"<title>"`, description `"Type: <type>"` plus `"\nStatus: <status>"` when known, location; the blueprints match on this text), end = reservation end or start + 1 h; accommodation check-in and check-out as timed events ("Check-in: <name>", "Check-out: <name>", 30 min) when times are known, otherwise all-day. Date-only `hotel` reservations are skipped (they duplicate stays). `uid` is stable (`trip-<id>`, `res-<trip>-<index or id>`, `stay-<trip>-<index>-in/out`). |

## To-do lists (extras, read-only, no `supported_features`)

| Key       | Name         | Items                                           |
| --------- | ------------ | ----------------------------------------------- |
| `packing` | Packing list | focus trip packing items; `checked` → COMPLETED |
| `todos`   | Trip to-dos  | focus trip to-dos; `due_date`, `description`    |

## Availability

Entities are unavailable when the last refresh failed. A sensor whose data
does not exist (no current trip) reports `None` (unknown) while remaining
available; `trip_status` is the definitive indicator. A sensor whose scope is
missing is not created at all (see [Missing scopes](#missing-scopes)).
