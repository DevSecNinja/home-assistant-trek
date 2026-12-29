# Dashboards

The integration ships its own Lovelace cards and a ready-made dashboard. They
load automatically with the integration: there is no resource to add and
nothing else to install. The cards are read-only.

## TREK dashboard

**Settings > Dashboards > Add dashboard > TREK** (under community dashboards)
creates a dashboard with one view per TREK account: the trip, upcoming
bookings, the [trip map](#trip-map), packing and to-dos (OAuth entries only),
travel statistics and the trips calendar. It follows new and removed accounts by itself. In YAML:

```yaml
strategy:
  type: custom:trek
  # Optional: only one account. The device ID is the last part of the URL of
  # the TREK device page.
  # device: 0123456789abcdef0123456789abcdef
```

To change it, open the dashboard and choose **Edit > Take control**: you get
the generated cards as a normal dashboard.

![TREK dashboard](../specs/002-trek-cards/evidence/ha-strategy-light.png)

## TREK cards

Add them to any dashboard with **Edit > Add card** and search for "TREK". Each
card has a visual editor. With one TREK account the card finds it by itself;
with more, pick the account in the editor (stored as `device`). Cards find
their entities through the device, so renaming entities does not break them.

| Card                        | Shows                                                                                                                                               | Options                                         |
| --------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------- |
| `custom:trek-trip-card`     | The current trip with "Day X of Y", or the next trip with a countdown; dates, budget and next booking. Without either, the days since the last trip | `device`, `title`                               |
| `custom:trek-bookings-card` | Upcoming bookings from the trips calendar, per day, with type icons                                                                                 | `device`, `title`, `days` (14), `max_items` (8) |
| `custom:trek-stats-card`    | Countries, cities\*, places\*, days, distance, trips and bucket list; tap for details                                                               | `device`, `title`                               |
| `custom:trek-packing-card`  | Packing and to-do progress with the open items; OAuth entries only                                                                                  | `device`, `title`, `max_items` (5)              |

`title: ""` hides a card's header; in the visual editor, delete the title text.
Entries that use an API key have no packing list or to-dos; the packing card
then explains that these need OAuth. Disabled TREK entities are left out, so
disabling the trips calendar removes the bookings card from the TREK
dashboard. Bookings are listed in time order in your time zone. When a refresh
of the bookings fails, the card keeps the last bookings it loaded and shows a
warning above them. Numbers follow the number format of your Home Assistant
profile.

\* The Cities visited and Places visited sensors are disabled by default, so
the stats card leaves those tiles out until you enable the sensors (see
[Entities](../README.md#entities)).

```yaml
type: custom:trek-bookings-card
device: 0123456789abcdef0123456789abcdef
days: 30
max_items: 10
```

The full card contract (options, entities and attributes the cards read) is
in [specs/002-trek-cards/contracts/card-v1.md](../specs/002-trek-cards/contracts/card-v1.md).

## Trip map

The current trip, or else the next one, is on Home Assistant's own map card
through `geo_location` entities. Places, stays and ideas have the source
`trek`; airports and stations have the source `trek_transport`:

- every itinerary place that has coordinates, named "Day N: place";
- every stay with coordinates;
- the airports and stations of bookings (OAuth and machine-client entries
  only, because TREK's API keys return no coordinates for bookings). A point
  used by several bookings appears once;
- unplanned places, named "Idea: place", when **Show unplanned places on the
  map** is on in the [options](../README.md#options). TREK only returns them
  to API keys.

The entities have no unique ID and no device. They follow the trip and
disappear when there is no current or next trip. Their state is the distance
from home in km; the attributes hold the account (the TREK device name), the
trip title, day, date, times, address, category and `kind` (`place`, `idea`,
`stay` or `transport`).

```yaml
type: map
geo_location_sources:
  - source: trek
    label_mode: icon
  - source: trek_transport
    label_mode: icon
    focus: false
auto_fit: true
```

`label_mode: icon` shows each point's icon instead of an abbreviation of its
name. `focus: false` keeps the airports out of the zoom, so the map fits the
destination rather than the whole flight. Without it the departure airport
at home zooms the map out to a whole continent. Leave the `trek_transport`
source out to hide airports and stations altogether.

The map card filters on the source only, so with several TREK accounts it
shows the points of all of them, also in the per-account views of the TREK
dashboard.

The map tiles come from the map provider Home Assistant uses (CARTO with
OpenStreetMap data by default), so your browser asks that provider for the
area around your trip. Routes between points and colours per day are out of
scope for this first version.

## Built-in cards only

If you prefer Home Assistant's own cards, this dashboard uses only those.
Replace `trek_ssouser` with the prefix of your own entities (the TREK device
name, for example `trek_jane` or `trek_trek_example_com`). Cards for the
OAuth-only entities (budget, packing, to-dos) can be left out when you use an
API key. The example leaves out Cities visited, Places visited and Unread
notifications because they are disabled by default. Enable them first (see
[Entities](../README.md#entities)) if you want to add them.

Add it with **Settings > Dashboards > Add dashboard**, open the new dashboard,
choose **Edit > Raw configuration editor** and paste:

<!-- demo-dashboard -->

```yaml
title: Travel
views:
  - title: Travel
    path: travel
    icon: mdi:airplane
    cards:
      - type: tile
        entity: sensor.trek_ssouser_trip_status
        name: TREK
      - type: conditional
        conditions:
          - condition: state
            entity: binary_sensor.trek_ssouser_travelling
            state: "on"
        card:
          type: entities
          title: Current trip
          entities:
            - entity: sensor.trek_ssouser_current_trip
              name: Trip
            - entity: sensor.trek_ssouser_current_trip_day
              name: Day
            - entity: sensor.trek_ssouser_next_booking
            - entity: sensor.trek_ssouser_next_booking_start
              format: relative
            - entity: sensor.trek_ssouser_return
              format: datetime
      - type: conditional
        conditions:
          - condition: state
            entity: binary_sensor.trek_ssouser_travelling
            state: "off"
        card:
          type: entities
          title: Next trip
          entities:
            - entity: sensor.trek_ssouser_next_trip
              name: Trip
            - entity: sensor.trek_ssouser_days_until_next_trip
            - entity: sensor.trek_ssouser_departure
              format: datetime
            - entity: sensor.trek_ssouser_next_booking
            - entity: sensor.trek_ssouser_last_trip
            - entity: sensor.trek_ssouser_days_since_last_trip
      - type: grid
        columns: 2
        square: false
        cards:
          - type: tile
            entity: sensor.trek_ssouser_trip_budget
          - type: tile
            entity: sensor.trek_ssouser_packing_progress
          - type: tile
            entity: sensor.trek_ssouser_open_to_dos
      - type: calendar
        initial_view: listWeek
        entities:
          - calendar.trek_ssouser_trips
      - type: map
        geo_location_sources:
          - source: trek
            label_mode: icon
          - source: trek_transport
            label_mode: icon
            focus: false
        auto_fit: true
      - type: todo-list
        entity: todo.trek_ssouser_packing_list
        hide_completed: true
      - type: todo-list
        entity: todo.trek_ssouser_trip_to_dos
      - type: glance
        title: Travel statistics
        columns: 3
        entities:
          - entity: sensor.trek_ssouser_trips
          - entity: sensor.trek_ssouser_countries_visited
          - entity: sensor.trek_ssouser_days_travelled
          - entity: sensor.trek_ssouser_distance_travelled
          - entity: sensor.trek_ssouser_bucket_list
```

The to-do lists are read-only: tick items off in TREK. The calendar shows
every trip and the bookings of the current and next trip.
