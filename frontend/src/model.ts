import { localKey, parseDate } from "./format";
import type { EntityKey, TrekAccount } from "./registry";
import type {
  CalendarEvent,
  HassEntity,
  HomeAssistant,
  TodoItem,
} from "./types";

const MISSING = new Set(["unknown", "unavailable", ""]);

export function entityFor(
  hass: Pick<HomeAssistant, "states">,
  account: TrekAccount,
  key: EntityKey,
): HassEntity | undefined {
  const entityId = account.entities[key];
  return entityId ? hass.states[entityId] : undefined;
}

/** The state of an entity, or undefined when it is unknown or unavailable. */
export function stateOf(entity: HassEntity | undefined): string | undefined {
  return entity && !MISSING.has(entity.state) ? entity.state : undefined;
}

export function numberOf(entity: HassEntity | undefined): number | undefined {
  const state = stateOf(entity);
  if (state === undefined) return undefined;
  const value = Number(state);
  return Number.isFinite(value) ? value : undefined;
}

// Duration sensors can be shown in another unit chosen by the user.
const DAYS_PER_UNIT: Record<string, number> = {
  w: 7,
  d: 1,
  h: 1 / 24,
  min: 1 / 1440,
  s: 1 / 86400,
  ms: 1 / 86400000,
  μs: 1 / 86400000000,
};

/** A duration sensor in whole days, whatever unit it is displayed in. */
export function daysOf(entity: HassEntity | undefined): number | undefined {
  const value = numberOf(entity);
  if (value === undefined) return undefined;
  const factor =
    DAYS_PER_UNIT[text(entity!.attributes.unit_of_measurement) ?? "d"];
  return factor === undefined ? undefined : Math.round(value * factor);
}

function text(value: unknown): string | undefined {
  return typeof value === "string" && value ? value : undefined;
}

function count(value: unknown): number | undefined {
  return typeof value === "number" && Number.isFinite(value)
    ? value
    : undefined;
}

/** All TREK entities of an account are unavailable: TREK cannot be reached. */
export function accountUnavailable(
  hass: Pick<HomeAssistant, "states">,
  account: TrekAccount,
): boolean {
  const states = Object.values(account.entities)
    .map((id) => hass.states[id])
    .filter((entity): entity is HassEntity => entity !== undefined);
  return (
    states.length > 0 &&
    states.every((entity) => entity.state === "unavailable")
  );
}

// Booking type icons follow the TREK reservation types.
const TYPE_ICONS: Record<string, string> = {
  flight: "mdi:airplane",
  train: "mdi:train",
  bus: "mdi:bus",
  car: "mdi:car",
  ferry: "mdi:ferry",
  cruise: "mdi:ferry",
  hotel: "mdi:bed",
  restaurant: "mdi:silverware-fork-knife",
  event: "mdi:ticket",
  tour: "mdi:map-marker-path",
  activity: "mdi:hiking",
  check_in: "mdi:door-open",
  check_out: "mdi:door-closed",
  other: "mdi:bookmark",
};

export function typeIcon(type: string | undefined): string {
  return TYPE_ICONS[type ?? "other"] ?? TYPE_ICONS.other!;
}

export function normaliseType(type: unknown): string {
  const value = typeof type === "string" ? type.trim().toLowerCase() : "";
  return value in TYPE_ICONS ? value : "other";
}

export interface Booking {
  title: string;
  type: string;
  start: string;
  end?: string;
  location?: string;
  status?: string;
  trip?: string;
}

export type TripMode = "current" | "upcoming" | "none";

export interface TripView {
  mode: TripMode;
  name?: string;
  start?: string;
  end?: string;
  day?: number;
  daysTotal?: number;
  /** 0 to 1 when travelling. */
  progress?: number;
  daysUntil?: number;
  /** Most recently ended trip, only without a current or next trip. */
  lastTrip?: string;
  daysSince?: number;
  departure?: string;
  return?: string;
  budget?: { amount: number; currency?: string };
  nextBooking?: Booking;
  entityId?: string;
}

export function tripView(
  hass: Pick<HomeAssistant, "states">,
  account: TrekAccount,
): TripView {
  const status = stateOf(entityFor(hass, account, "trip_status"));
  const current = entityFor(hass, account, "current_trip");
  const next = entityFor(hass, account, "next_trip");
  const view: TripView = { mode: "none" };

  if (stateOf(current) !== undefined && status !== "upcoming") {
    view.mode = "current";
    view.name = stateOf(current);
    view.start = text(current!.attributes.start_date);
    view.end = text(current!.attributes.end_date);
    view.entityId = current!.entity_id;
    const day = entityFor(hass, account, "current_trip_day");
    view.day = numberOf(day);
    view.daysTotal = count(day?.attributes.days_total);
    if (view.day !== undefined && view.daysTotal) {
      view.progress = Math.min(1, Math.max(0, view.day / view.daysTotal));
    }
  } else if (stateOf(next) !== undefined) {
    view.mode = "upcoming";
    view.name = stateOf(next);
    view.start = text(next!.attributes.start_date);
    view.end = text(next!.attributes.end_date);
    view.entityId = next!.entity_id;
    view.daysUntil = daysOf(entityFor(hass, account, "days_until_next_trip"));
  }
  if (view.mode === "none") {
    const last = stateOf(entityFor(hass, account, "last_trip"));
    const since = daysOf(entityFor(hass, account, "days_since_last_trip"));
    if (last !== undefined && since !== undefined) {
      view.lastTrip = last;
      view.daysSince = since;
    }
    return view;
  }

  view.departure = stateOf(entityFor(hass, account, "trip_departure"));
  view.return = stateOf(entityFor(hass, account, "trip_return"));
  const budget = entityFor(hass, account, "trip_budget");
  const amount = numberOf(budget);
  if (amount !== undefined) {
    view.budget = {
      amount,
      currency: text(budget!.attributes.unit_of_measurement),
    };
  }
  const reservation = entityFor(hass, account, "next_reservation");
  const title = stateOf(reservation);
  const start =
    text(reservation?.attributes.start) ??
    stateOf(entityFor(hass, account, "next_reservation_start"));
  if (title !== undefined && start) {
    view.nextBooking = {
      title,
      type: normaliseType(reservation!.attributes.type),
      start,
      end: text(reservation!.attributes.end),
      location: text(reservation!.attributes.location),
      status: text(reservation!.attributes.status),
      trip: text(reservation!.attributes.trip),
    };
  }
  return view;
}

export const STAT_KEYS = [
  "countries_visited",
  "cities_visited",
  "places_visited",
  "days_travelled",
  "distance_travelled",
  "total_trips",
  "bucket_list",
] as const satisfies readonly EntityKey[];

export type StatKey = (typeof STAT_KEYS)[number];

export interface StatTile {
  key: StatKey;
  entityId: string;
  value?: number;
  unit?: string;
  icon: string;
}

const STAT_ICONS: Record<StatKey, string> = {
  countries_visited: "mdi:flag",
  cities_visited: "mdi:city",
  places_visited: "mdi:map-marker",
  days_travelled: "mdi:calendar-check",
  distance_travelled: "mdi:map-marker-distance",
  total_trips: "mdi:bag-suitcase",
  bucket_list: "mdi:format-list-checks",
};

export function statsView(
  hass: Pick<HomeAssistant, "states">,
  account: TrekAccount,
): StatTile[] {
  const tiles: StatTile[] = [];
  for (const key of STAT_KEYS) {
    const entity = entityFor(hass, account, key);
    if (!entity) continue;
    const unit = text(entity.attributes.unit_of_measurement);
    tiles.push({
      key,
      entityId: entity.entity_id,
      value: numberOf(entity),
      unit: key === "distance_travelled" ? unit : undefined,
      icon: STAT_ICONS[key],
    });
  }
  return tiles;
}

export interface ListProgress {
  entityId?: string;
  done?: number;
  total?: number;
  open?: number;
}

export interface PackingView {
  /** Neither packing nor to-do entities exist: an API-key entry. */
  unsupported: boolean;
  packing: ListProgress;
  todos: ListProgress;
}

export function packingView(
  hass: Pick<HomeAssistant, "states">,
  account: TrekAccount,
): PackingView {
  const keys: EntityKey[] = [
    "packing_progress",
    "open_todos",
    "packing",
    "todos",
  ];
  const unsupported = keys.every((key) => !account.entities[key]);
  const progress = entityFor(hass, account, "packing_progress");
  const packingList = entityFor(hass, account, "packing");
  const todoList = entityFor(hass, account, "todos");
  const packed = count(progress?.attributes.packed);
  const total = count(progress?.attributes.total);
  const packing: ListProgress = { entityId: account.entities.packing };
  if (packed !== undefined && total !== undefined) {
    packing.done = packed;
    packing.total = total;
    packing.open = total - packed;
  } else {
    packing.open = numberOf(packingList);
  }
  const todos: ListProgress = {
    entityId: account.entities.todos,
    open:
      numberOf(entityFor(hass, account, "open_todos")) ?? numberOf(todoList),
  };
  return { unsupported, packing, todos };
}

/** Complete a list progress with the items read through the websocket. */
export function withItems(
  progress: ListProgress,
  items: TodoItem[] | undefined,
) {
  if (!items) return progress;
  const done = items.filter((item) => item.status === "completed").length;
  return {
    ...progress,
    done,
    total: items.length,
    open: items.length - done,
  };
}

export function openItems(items: TodoItem[] | undefined): TodoItem[] {
  return (items ?? []).filter((item) => item.status === "needs_action");
}

function eventTime(value: CalendarEvent["start"]): string | undefined {
  if (typeof value === "string") return value;
  return value?.dateTime ?? value?.date;
}

/**
 * Bookings from the trips calendar. Trip events (`trip-<id>`) are the trips
 * themselves and stay out; check-in and check-out events become their own
 * types. The booking type is in the description, as `Type: <type>`.
 * Bookings are in chronological order in the display time zone, with a day's
 * all-day bookings first.
 */
export function bookingEvents(
  events: CalendarEvent[],
  hass: Parameters<typeof localKey>[0],
): Booking[] {
  const bookings: Booking[] = [];
  for (const event of events) {
    const uid = event.uid ?? "";
    if (uid.startsWith("trip-")) continue;
    const start = eventTime(event.start);
    if (!start) continue;
    let type: string;
    let status: string | undefined;
    let title = event.summary;
    if (uid.startsWith("stay-")) {
      type = uid.endsWith("-out") ? "check_out" : "check_in";
      title = title.replace(/^Check-(?:in|out):\s*/, "");
    } else {
      const description = event.description ?? "";
      type = normaliseType(/^Type:\s*(.+)$/m.exec(description)?.[1]);
      status = /^Status:\s*(.+)$/m.exec(description)?.[1]?.trim();
    }
    bookings.push({
      title,
      type,
      start,
      end: eventTime(event.end),
      location: event.location ?? undefined,
      status,
    });
  }
  const keys = new Map(
    bookings.map((booking) => [
      booking,
      [
        localKey(hass, booking.start),
        parseDate(booking.start)?.date.getTime() ?? 0,
      ] as const,
    ]),
  );
  // The instant breaks ties between repeated wall-clock times around DST.
  return bookings.sort((a, b) => {
    const [keyA, timeA] = keys.get(a)!;
    const [keyB, timeB] = keys.get(b)!;
    return keyA.localeCompare(keyB) || timeA - timeB;
  });
}

export interface BookingGroup {
  day: string;
  bookings: Booking[];
}

export function groupByDay(
  bookings: Booking[],
  dayOf: (value: string) => string,
): BookingGroup[] {
  const groups = new Map<string, Booking[]>();
  for (const booking of bookings) {
    const day = dayOf(booking.start);
    groups.set(day, [...(groups.get(day) ?? []), booking]);
  }
  return [...groups]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([day, items]) => ({ day, bookings: items }));
}
