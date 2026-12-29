# Data Model: TREK integration

The authoritative definitions are code:

- Domain model (transport independent): `custom_components/trek/api/models.py`
- Client protocol and errors: `custom_components/trek/api/__init__.py`,
  `custom_components/trek/api/errors.py`
- Coordinator snapshot and runtime data: `custom_components/trek/data.py`

## Source mapping

| Model                         | REST `/api/v1` (API key)                                                                                         | MCP tool (OAuth)                                                                                                                                                                                                         |
| ----------------------------- | ---------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `TrekAccount`                 | none (keys are opaque, see research R7); entry title uses the host                                               | `GET /oauth/userinfo` → `sub`, `preferred_username`, `email`                                                                                                                                                             |
| `Trip`                        | `GET /trips` → `trips[]`, `archived` bool                                                                        | `list_trips` → `trips[]`, `is_archived` 0/1                                                                                                                                                                              |
| `TripDetail.days`             | `trips/{id}` → `days[]` with `places[]` (`lat`, `lng`)                                                           | `get_trip_summary` → `days[]` + `assignments[].place` (`lat`, `lng`)                                                                                                                                                     |
| `TripDetail.unplanned_places` | `trips/{id}` → `unplanned_places[]` (same shape as `days[].places[]`)                                            | not in `get_trip_summary`; always empty                                                                                                                                                                                  |
| `Reservation`                 | `days[].reservations[]` + `unscheduled_reservations[]`; `time`/`end_time` are `YYYY-MM-DD` or `YYYY-MM-DDTHH:MM` | `get_trip_summary.reservations[]`: `reservation_time`, `reservation_end_time`, `id`, `trip_id`, `endpoints[]` (`role` `from`/`stop`/`to`, `sequence`, `name`, `code`, `lat`, `lng`; rows without a position are skipped) |
| `Accommodation`               | `accommodations[]`: `name`, `start_date`, `end_date`, `check_in`, `check_out`, `lat`, `lng`                      | `get_trip_summary.accommodations[]`: `place_name`, `place_address`, day ids mapped to dates via `days[]`, `check_in`, `check_out`, `place_lat`, `place_lng`                                                              |
| `Budget`                      | not available (`None`)                                                                                           | `get_trip_summary.budget`: `currency`, `total`, `by_category`, `item_count`, `unconverted_item_ids`                                                                                                                      |
| packing                       | not available                                                                                                    | `get_trip_summary.packing.items[]` (`checked` 0/1)                                                                                                                                                                       |
| todos                         | not available                                                                                                    | `get_trip_summary.todos[]` (`checked`, `due_date`, `description`)                                                                                                                                                        |
| `TravelStats`                 | `GET /stats`: `total_*`, `last_trip` (`StatsTrip`: `title`, dates, `countries`)                                  | `get_atlas_stats.travel`: `totalTrips`, `countries`, `cities`, `totalPlaces`, `totalDays`, `totalDistanceKm`; no `last_trip`                                                                                             |
| `BucketItem`                  | `GET /bucket-list` → `items[]`, `target_date`                                                                    | `list_bucket_list`                                                                                                                                                                                                       |
| unread notifications          | not available                                                                                                    | `get_unread_notification_count` → `count`                                                                                                                                                                                |

Unknown fields are ignored. Missing optional fields map to `None`.
`Reservation.endpoints` is always empty over `/api/v1`, which has no
coordinates for bookings (`TrekClient.supports_transport_points` is `False`).
The coordinates feed the `geo_location` map points of the focus trip (see
[ha-entities.md](contracts/ha-entities.md#geo-location-trip-map)).

## Derived state (coordinator)

- **Trip classification** relative to `today` in the HA time zone: current if
  `start_date <= today <= end_date`; upcoming if `start_date > today`; past
  otherwise. Trips without dates are never current/upcoming. Archived trips are
  dropped unless the `include_archived` option is on.
- **Current**: among current trips, the latest `start_date` (ties: highest id).
  **Upcoming**: earliest `start_date` (ties: lowest id). **Last**: among
  trips with `end_date < today`, the latest `end_date` (ties: latest
  `start_date`, then highest id); trip list data only, no details.
  **Last countries**: `TravelStats.last_trip.countries` when its `title`,
  `start_date` and `end_date` equal those of the last trip, else `None`.
- **Status**: `travelling` if current, `upcoming` if only upcoming, else `none`.
- **Departure / return**: see the `TrekSnapshot` docstring.
- **Next reservation**: smallest aware start ≥ `fetched_at` among the timed
  reservations of the current and upcoming trip.

## Scopes

`TrekClient.granted_scopes` is `None` when unknown (every scope counts as
granted), otherwise:

- OAuth: the `scope` of the current token, read again after every refresh.
- Client credentials: the `scope` of the last token response. Scopes the
  machine client may not use (`invalid_scope`) are dropped from the request.
- API key: every key scope minus those TREK refused with 403
  `API_SCOPE_FORBIDDEN`, probed at validation and learnt at every refusal.

`TrekSnapshot.missing_scopes` are the optional scopes not granted, in request
order, and `blocked_features` the features they feed (see
`custom_components/trek/scopes.py`). Blocked data is left empty (`()` or
`None`) and is not fetched.

## State transitions

`none` → `upcoming` (trip created) → `travelling` (start date reached) →
`none`/`upcoming` (day after end date). Transitions are evaluated on each
refresh and at local midnight (the coordinator schedules a refresh at the next
midnight so date boundaries do not wait for the poll interval).
