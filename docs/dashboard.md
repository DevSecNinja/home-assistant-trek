# Dashboards

## Built-in cards only

If you prefer Home Assistant's own cards, this dashboard uses only those.
Replace `trek_ssouser` with the prefix of your own entities (the TREK device
name, for example `trek_jane` or `trek_trek_example_com`). Cards for the
OAuth-only entities (budget, packing, to-dos) can be left out when you use an
API key.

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
          - type: tile
            entity: sensor.trek_ssouser_unread_notifications
      - type: calendar
        initial_view: listWeek
        entities:
          - calendar.trek_ssouser_trips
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
          - entity: sensor.trek_ssouser_cities_visited
          - entity: sensor.trek_ssouser_places_visited
          - entity: sensor.trek_ssouser_days_travelled
          - entity: sensor.trek_ssouser_bucket_list
```

The to-do lists are read-only: tick items off in TREK. The calendar shows
every trip and the bookings of the current and next trip.
