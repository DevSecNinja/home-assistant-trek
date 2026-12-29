import type {
  CalendarEvent,
  HassEntity,
  HomeAssistant,
  TodoItem,
} from "../../src/types";

/**
 * A synthetic Home Assistant with TREK entities, shared by the component
 * tests and the browser harness. All values are fictional.
 */
export interface FixtureOptions {
  /** OAuth entry with extras, API-key entry without, both, or none. */
  accounts?: ("oauth" | "apikey")[];
  language?: string;
  /** Trip state of the OAuth account. */
  trip?: "travelling" | "upcoming" | "none";
  /** Make the registry websocket fail to exercise the display fallback. */
  registryDenied?: boolean;
  unavailable?: boolean;
}

interface Account {
  entry: string;
  device: string;
  name: string;
  slug: string;
  states: Record<string, [string, Record<string, unknown>?]>;
}

export const OAUTH = {
  entry: "01OAUTHENTRY",
  device: "dev-oauth",
  slug: "trek_admin",
};
export const APIKEY = {
  entry: "01APIKEYENTRY",
  device: "dev-apikey",
  slug: "trek_demo",
};

const DOMAINS: Record<string, string> = {
  travelling: "binary_sensor",
  trips: "calendar",
  packing: "todo",
  todos: "todo",
};

function oauthStates(
  trip: FixtureOptions["trip"] = "travelling",
): Account["states"] {
  const travelling = trip === "travelling";
  const upcoming = trip === "upcoming";
  const portugal = {
    trip_id: 7,
    start_date: "2026-07-01",
    end_date: "2026-07-14",
    currency: "EUR",
  };
  const japan = {
    trip_id: 9,
    start_date: "2026-10-03",
    end_date: "2026-10-17",
    currency: "JPY",
  };
  const none = trip === "none";
  return {
    trip_status: [trip],
    travelling: [travelling ? "on" : "off"],
    current_trip: travelling ? ["Summer in Portugal", portugal] : ["unknown"],
    current_trip_day: travelling ? ["5", { days_total: 14 }] : ["unknown"],
    next_trip: none ? ["unknown"] : ["Autumn in Japan", japan],
    days_until_next_trip: none
      ? ["unknown"]
      : [upcoming ? "3" : "90", { unit_of_measurement: "d" }],
    trip_departure: none
      ? ["unknown"]
      : [
          travelling
            ? "2026-07-01T05:30:00+00:00"
            : "2026-10-03T08:10:00+00:00",
        ],
    trip_return: none
      ? ["unknown"]
      : [
          travelling
            ? "2026-07-14T16:00:00+00:00"
            : "2026-10-17T11:00:00+00:00",
        ],
    next_reservation: none
      ? ["unknown"]
      : [
          "Lisbon to Porto",
          {
            type: "train",
            start: "2026-07-06T07:15:00+00:00",
            end: "2026-07-06T10:05:00+00:00",
            location: "Lisboa Santa Apolónia",
            status: "confirmed",
            trip: "Summer in Portugal",
          },
        ],
    next_reservation_start: none ? ["unknown"] : ["2026-07-06T07:15:00+00:00"],
    last_trip: [
      "Spring in Rome",
      {
        trip_id: 5,
        start_date: "2026-04-10",
        end_date: "2026-04-14",
        currency: "EUR",
      },
    ],
    days_since_last_trip: ["40", { unit_of_measurement: "d" }],
    total_trips: ["12"],
    countries_visited: ["9"],
    cities_visited: ["31"],
    places_visited: ["148"],
    days_travelled: ["96", { unit_of_measurement: "d" }],
    distance_travelled: ["48210.4", { unit_of_measurement: "km" }],
    bucket_list: ["7", { items: ["Iceland", "Patagonia"] }],
    trip_budget: [
      "2450",
      { unit_of_measurement: "EUR", by_category: { Transport: 900 } },
    ],
    packing_progress: ["60", { unit_of_measurement: "%", packed: 3, total: 5 }],
    open_todos: ["2"],
    unread_notifications: ["1"],
    trips: ["off", { message: "Lisbon to Porto" }],
    packing: ["2"],
    todos: ["2"],
  };
}

function apikeyStates(): Account["states"] {
  return {
    trip_status: ["upcoming"],
    travelling: ["off"],
    current_trip: ["unknown"],
    current_trip_day: ["unknown"],
    next_trip: [
      "City break Vienna",
      { trip_id: 3, start_date: "2026-07-20", end_date: "2026-07-23" },
    ],
    days_until_next_trip: ["15", { unit_of_measurement: "d" }],
    trip_departure: ["2026-07-20T06:00:00+00:00"],
    trip_return: ["2026-07-23T19:00:00+00:00"],
    next_reservation: ["unknown"],
    next_reservation_start: ["unknown"],
    total_trips: ["4"],
    countries_visited: ["3"],
    cities_visited: ["5"],
    places_visited: ["22"],
    days_travelled: ["18", { unit_of_measurement: "d" }],
    distance_travelled: ["6120", { unit_of_measurement: "km" }],
    trips: ["off"],
  };
}

export const CALENDAR_EVENTS: CalendarEvent[] = [
  {
    summary: "Summer in Portugal",
    start: { date: "2026-07-01" },
    end: { date: "2026-07-15" },
    uid: "trip-7",
  },
  {
    summary: "Lisbon to Porto",
    start: { dateTime: "2026-07-06T09:15:00+02:00" },
    end: { dateTime: "2026-07-06T12:05:00+02:00" },
    description: "Type: train\nStatus: confirmed",
    location: "Lisboa Santa Apolónia",
    uid: "res-7-1",
  },
  {
    summary: "Check-in: Casa do Rio",
    start: { dateTime: "2026-07-06T15:00:00+02:00" },
    end: { dateTime: "2026-07-06T15:30:00+02:00" },
    location: "Rua do Rio 10, Porto",
    uid: "stay-7-0-in",
  },
  {
    summary: "Port wine cellar tour",
    start: { dateTime: "2026-07-07T16:00:00+02:00" },
    end: { dateTime: "2026-07-07T18:00:00+02:00" },
    description: "Type: tour\nStatus: pending",
    location: "Vila Nova de Gaia",
    uid: "res-7-2",
  },
  {
    summary: "Car rental",
    start: { date: "2026-07-09" },
    end: { date: "2026-07-12" },
    description: "Type: car",
    uid: "res-7-3",
  },
  {
    summary: "Porto to Lisbon",
    start: { dateTime: "2026-07-14T08:30:00+02:00" },
    end: { dateTime: "2026-07-14T09:25:00+02:00" },
    description: "Type: flight\nStatus: confirmed",
    location: "OPO",
    uid: "res-7-4",
  },
];

export const TODO_ITEMS: Record<string, TodoItem[]> = {
  packing: [
    { uid: "p1", summary: "Passport", status: "completed" },
    { uid: "p2", summary: "Sunscreen", status: "completed" },
    { uid: "p3", summary: "Swimwear", status: "completed" },
    { uid: "p4", summary: "Power adapter", status: "needs_action" },
    { uid: "p5", summary: "Hiking shoes", status: "needs_action" },
  ],
  todos: [
    {
      uid: "t1",
      summary: "Book airport transfer",
      status: "needs_action",
      due: "2026-07-08",
    },
    { uid: "t2", summary: "Check in online", status: "needs_action" },
    { uid: "t3", summary: "Exchange money", status: "completed" },
  ],
};

export interface FakeHass extends HomeAssistant {
  calls: { ws: Record<string, unknown>[]; api: string[] };
  /** Return a copy with changed states, as Home Assistant does on updates. */
  withStates(changes: Record<string, string>): FakeHass;
}

export function createHass(options: FixtureOptions = {}): FakeHass {
  const accounts: Account[] = [];
  for (const kind of options.accounts ?? ["oauth"]) {
    accounts.push(
      kind === "oauth"
        ? { ...OAUTH, name: "TREK admin", states: oauthStates(options.trip) }
        : { ...APIKEY, name: "TREK demo", states: apikeyStates() },
    );
  }
  const states: Record<string, HassEntity> = {};
  const entities: HomeAssistant["entities"] = {};
  const registry: Record<string, unknown>[] = [];
  const devices: HomeAssistant["devices"] = {};
  const lists: Record<string, TodoItem[]> = {};
  const calendars = new Set<string>();
  for (const account of accounts) {
    devices[account.device] = {
      id: account.device,
      name: account.name,
      config_entries: [account.entry],
    };
    for (const [key, [state, attributes]] of Object.entries(account.states)) {
      const entityId = `${DOMAINS[key] ?? "sensor"}.${account.slug}_${key}`;
      states[entityId] = {
        entity_id: entityId,
        state: options.unavailable ? "unavailable" : state,
        attributes: attributes ?? {},
        last_updated: "2026-07-05T08:00:00+00:00",
      };
      entities[entityId] = {
        entity_id: entityId,
        device_id: account.device,
        platform: "trek",
        translation_key: key,
      };
      registry.push({
        entity_id: entityId,
        unique_id: `${account.entry}_${key}`,
        platform: "trek",
        config_entry_id: account.entry,
        device_id: account.device,
      });
      if (key === "packing" || key === "todos")
        lists[entityId] = TODO_ITEMS[key]!;
      if (key === "trips" && account.entry === OAUTH.entry)
        calendars.add(entityId);
    }
  }
  // Unrelated entities must be ignored, including look-alike IDs.
  states["sensor.trek_lookalike_trip_status"] = {
    entity_id: "sensor.trek_lookalike_trip_status",
    state: "travelling",
    attributes: {},
  };
  registry.push({
    entity_id: "sensor.trek_lookalike_trip_status",
    unique_id: "other_trip_status",
    platform: "template",
    config_entry_id: null,
  });

  const calls: FakeHass["calls"] = { ws: [], api: [] };
  const language = options.language ?? "en";
  const hass: FakeHass = {
    states,
    entities,
    devices,
    language,
    locale: { language, time_format: "24", time_zone: "server" },
    config: { time_zone: "Europe/Amsterdam" },
    calls,
    async callWS<T>(message: Record<string, unknown>): Promise<T> {
      calls.ws.push(message);
      if (message.type === "config/entity_registry/list") {
        if (options.registryDenied) throw new Error("unauthorized");
        return registry as T;
      }
      if (message.type === "todo/item/list") {
        const items = lists[message.entity_id as string];
        if (!items) throw new Error("not found");
        return { items } as T;
      }
      throw new Error(`unexpected ${String(message.type)}`);
    },
    async callApi<T>(_method: "GET", path: string): Promise<T> {
      calls.api.push(path);
      const entityId = decodeURIComponent(
        path.split("?")[0]!.replace("calendars/", ""),
      );
      return (calendars.has(entityId) ? CALENDAR_EVENTS : []) as T;
    },
    withStates(changes) {
      const next = { ...states };
      for (const [entityId, state] of Object.entries(changes)) {
        next[entityId] = { ...next[entityId]!, state };
      }
      return { ...hass, states: next };
    },
  };
  return hass;
}
