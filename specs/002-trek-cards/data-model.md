# Data model: Bundled TREK Lovelace cards

The cards hold no persistent data. These are the in-memory shapes they build
from Home Assistant state; the wire contract is in
[contracts/card-v1.md](./contracts/card-v1.md).

## TrekAccount

| Field      | Type                          | Source                                  |
| ---------- | ----------------------------- | --------------------------------------- |
| `entryId`  | string                        | registry `config_entry_id`              |
| `deviceId` | string or null                | registry `device_id`                    |
| `name`     | string                        | device `name_by_user`, `name`, entry ID |
| `entities` | map of entity key → entity ID | registry entries of the entry           |

Selection: `device` and/or `entry` from the card config must match; without
them the only account is used, otherwise the card asks to choose (`choose`),
says there is none (`none`) or that the chosen one is gone (`not_found`).

## TripView

`mode` is `current` (a current trip and `trip_status` is not `upcoming`),
`upcoming` (a next trip) or `none`. Carries `name`, `start`, `end`, `day`,
`daysTotal`, `progress` (0–1), `daysUntil`, `departure`, `return`,
`budget {amount, currency}` and `nextBooking`.

## Booking

`title`, `type` (normalised to a known TREK type or `other`), `start`, `end`,
`location`, `status`, `trip`. From `next_reservation` attributes or calendar
events. Grouped per local day for the bookings card.

## StatTile

`key` (one of `countries_visited`, `cities_visited`, `places_visited`,
`days_travelled`, `distance_travelled`, `total_trips`, `bucket_list`),
`entityId`, `value`, `unit`, `icon`. Only keys with an entity are shown.

## PackingView

`unsupported` (no packing or to-do entity at all), and per list
(`packing`, `todos`): `entityId`, `done`, `total`, `open`. Counts come from
`packing_progress` / `open_todos` and are replaced by the item list once
`todo/item/list` returns. Open items are those with status `needs_action`.

## Card state

| State      | Shown when                                                                                       |
| ---------- | ------------------------------------------------------------------------------------------------ |
| loading    | accounts not discovered yet                                                                      |
| message    | no account, choose an account, account gone, unavailable                                         |
| content    | the card body                                                                                    |
| list error | calendar request failed (bookings card), or to-do request failed (packing card keeps its counts) |
