import { describe, expect, it } from "vitest";
import {
  accountUnavailable,
  bookingEvents,
  groupByDay,
  numberOf,
  openItems,
  packingView,
  statsView,
  tripView,
  typeIcon,
  withItems,
} from "../../src/model";
import { trekAccounts } from "../../src/registry";
import { CALENDAR_EVENTS, createHass, TODO_ITEMS } from "../fixtures/hass";

async function setup(options = {}) {
  const hass = createHass(options);
  const [account] = await trekAccounts(hass);
  return { hass, account: account! };
}

describe("tripView", () => {
  it("shows the current trip with day progress, budget and next booking", async () => {
    const { hass, account } = await setup();
    const view = tripView(hass, account);
    expect(view).toMatchObject({
      mode: "current",
      name: "Summer in Portugal",
      start: "2026-07-01",
      end: "2026-07-14",
      day: 5,
      daysTotal: 14,
      budget: { amount: 2450, currency: "EUR" },
      nextBooking: {
        title: "Lisbon to Porto",
        type: "train",
        status: "confirmed",
      },
    });
    expect(view.progress).toBeCloseTo(5 / 14);
  });

  it("falls back to the next trip with a countdown", async () => {
    const { hass, account } = await setup({ trip: "upcoming" });
    expect(tripView(hass, account)).toMatchObject({
      mode: "upcoming",
      name: "Autumn in Japan",
      daysUntil: 3,
      departure: "2026-10-03T08:10:00+00:00",
    });
    const until = hass.states["sensor.trek_admin_days_until_next_trip"]!;
    until.state = "4320";
    until.attributes = { unit_of_measurement: "min" };
    expect(tripView(hass, account).daysUntil).toBe(3);
  });

  it("reports no trip, and tolerates missing day totals and booking types", async () => {
    const { hass, account } = await setup({ trip: "none" });
    expect(tripView(hass, account)).toEqual({
      mode: "none",
      lastTrip: "Spring in Rome",
      daysSince: 40,
    });
    const since = hass.states["sensor.trek_admin_days_since_last_trip"]!;
    since.state = "960";
    since.attributes = { unit_of_measurement: "h" };
    expect(tripView(hass, account).daysSince).toBe(40);
    since.attributes = {};
    expect(tripView(hass, account).daysSince).toBe(960);
    since.attributes = { unit_of_measurement: "fortnight" };
    expect(tripView(hass, account)).toEqual({ mode: "none" });
    since.state = "unknown";
    expect(tripView(hass, account)).toEqual({ mode: "none" });
    const current = await setup();
    const day = current.hass.states["sensor.trek_admin_current_trip_day"]!;
    day.attributes = {};
    const res = current.hass.states["sensor.trek_admin_next_reservation"]!;
    res.attributes = { start: "2026-07-06T07:15:00+00:00", type: 5 };
    const budget = current.hass.states["sensor.trek_admin_trip_budget"]!;
    budget.attributes = {};
    const view = tripView(current.hass, current.account);
    expect(view.progress).toBeUndefined();
    expect(view.nextBooking?.type).toBe("other");
    expect(view.budget).toEqual({ amount: 2450, currency: undefined });
  });

  it("uses the reservation start sensor when the attribute is missing", async () => {
    const { hass, account } = await setup();
    hass.states["sensor.trek_admin_next_reservation"]!.attributes = {};
    expect(tripView(hass, account).nextBooking?.start).toBe(
      "2026-07-06T07:15:00+00:00",
    );
  });
});

describe("stats and packing", () => {
  it("builds stat tiles in a fixed order with the distance unit", async () => {
    const { hass, account } = await setup();
    const tiles = statsView(hass, account);
    expect(tiles.map((t) => t.key)).toEqual([
      "countries_visited",
      "cities_visited",
      "places_visited",
      "days_travelled",
      "distance_travelled",
      "total_trips",
      "bucket_list",
    ]);
    expect(tiles[4]).toMatchObject({ value: 48210.4, unit: "km" });
    expect(tiles[3]!.unit).toBeUndefined();
  });

  it("leaves out the stats the integration disables by default", async () => {
    const hass = createHass();
    const registry = (await hass.callWS({
      type: "config/entity_registry/list",
    })) as { unique_id: string; disabled_by?: string | null }[];
    for (const entry of registry) {
      if (/_(cities|places)_visited$/.test(entry.unique_id)) {
        entry.disabled_by = "integration";
      }
    }
    const [account] = await trekAccounts(hass);
    expect(statsView(hass, account!).map((t) => t.key)).toEqual([
      "countries_visited",
      "days_travelled",
      "distance_travelled",
      "total_trips",
      "bucket_list",
    ]);
  });

  it("marks API-key accounts as unsupported for packing", async () => {
    const hass = createHass({ accounts: ["apikey"] });
    const [account] = await trekAccounts(hass);
    expect(packingView(hass, account!).unsupported).toBe(true);
    expect(statsView(hass, { ...account!, entities: {} })).toEqual([]);
  });

  it("reads packing progress and open to-dos", async () => {
    const { hass, account } = await setup();
    const view = packingView(hass, account);
    expect(view.unsupported).toBe(false);
    expect(view.packing).toMatchObject({ done: 3, total: 5, open: 2 });
    expect(view.todos.open).toBe(2);
    hass.states["sensor.trek_admin_packing_progress"]!.attributes = {};
    const fallback = packingView(hass, account).packing;
    expect(fallback.open).toBe(2);
    expect(fallback.done).toBeUndefined();
    expect(withItems(view.todos, TODO_ITEMS.todos)).toMatchObject({
      done: 1,
      total: 3,
      open: 2,
    });
    expect(withItems(view.todos, undefined)).toBe(view.todos);
    expect(openItems(TODO_ITEMS.packing).map((i) => i.summary)).toEqual([
      "Power adapter",
      "Hiking shoes",
    ]);
    expect(openItems(undefined)).toEqual([]);
  });

  it("detects an unavailable account and parses numbers", async () => {
    const { hass, account } = await setup({ unavailable: true });
    expect(accountUnavailable(hass, account)).toBe(true);
    const fine = await setup();
    expect(accountUnavailable(fine.hass, fine.account)).toBe(false);
    expect(
      accountUnavailable(fine.hass, { ...fine.account, entities: {} }),
    ).toBe(false);
    expect(
      numberOf({ entity_id: "x", state: "abc", attributes: {} }),
    ).toBeUndefined();
    expect(numberOf(undefined)).toBeUndefined();
  });
});

const AMSTERDAM = { config: { time_zone: "Europe/Amsterdam" } };

describe("bookings", () => {
  it("parses calendar events into typed bookings without the trip itself", () => {
    const bookings = bookingEvents(CALENDAR_EVENTS, AMSTERDAM);
    expect(bookings.map((b) => [b.title, b.type])).toEqual([
      ["Lisbon to Porto", "train"],
      ["Casa do Rio", "check_in"],
      ["Port wine cellar tour", "tour"],
      ["Car rental", "car"],
      ["Porto to Lisbon", "flight"],
    ]);
    expect(bookings[2]!.status).toBe("pending");
    expect(bookings[3]!.end).toBe("2026-07-12");
  });

  it("handles check-outs, unknown types, string times and missing starts", () => {
    const bookings = bookingEvents(
      [
        {
          summary: "Check-out: Hotel",
          start: "2026-07-03T10:00:00Z",
          end: "",
          uid: "stay-1-0-out",
        },
        {
          summary: "Mystery",
          start: { dateTime: "2026-07-02T10:00:00Z" },
          end: {},
          description: "Type: Balloon",
        },
        { summary: "No start", start: {}, end: {} },
        {
          summary: "Untyped",
          start: { date: "2026-07-01" },
          end: { date: "2026-07-02" },
          uid: null,
          description: null,
        },
      ],
      AMSTERDAM,
    );
    expect(bookings.map((b) => [b.title, b.type])).toEqual([
      ["Untyped", "other"],
      ["Mystery", "other"],
      ["Hotel", "check_out"],
    ]);
    expect(typeIcon("check_out")).toBe("mdi:door-closed");
    expect(typeIcon(undefined)).toBe("mdi:bookmark");
    expect(typeIcon("nope")).toBe("mdi:bookmark");
  });

  it("orders all-day and timed bookings in the display time zone", () => {
    const events = [
      { summary: "Museum day", start: { date: "2026-07-07" }, end: {} },
      {
        summary: "Late flight",
        start: { dateTime: "2026-07-07T09:00:00Z" },
        end: {},
      },
      {
        summary: "Second fall-back hour",
        start: { dateTime: "2026-11-01T06:30:00Z" },
        end: {},
      },
      {
        summary: "First fall-back hour",
        start: { dateTime: "2026-11-01T05:30:00Z" },
        end: {},
      },
    ];
    const honolulu = { config: { time_zone: "Pacific/Honolulu" } };
    // 23:00 on 6 July in Honolulu comes before the all-day booking of 7 July.
    expect(
      bookingEvents(events.slice(0, 2), honolulu).map((b) => b.title),
    ).toEqual(["Late flight", "Museum day"]);
    // In Amsterdam the flight is at 11:00 on 7 July, after the all-day booking.
    expect(
      bookingEvents(events.slice(0, 2), AMSTERDAM).map((b) => b.title),
    ).toEqual(["Museum day", "Late flight"]);
    // Both are 01:30 in New York on 1 November; the instant breaks the tie.
    expect(
      bookingEvents(events.slice(2), {
        config: { time_zone: "America/New_York" },
      }).map((b) => b.title),
    ).toEqual(["First fall-back hour", "Second fall-back hour"]);
  });

  it("groups bookings by day in day order", () => {
    const bookings = bookingEvents(CALENDAR_EVENTS, AMSTERDAM);
    const groups = groupByDay(bookings, (value) => value.slice(0, 10));
    expect(groups.map((g) => [g.day, g.bookings.length])).toEqual([
      ["2026-07-06", 2],
      ["2026-07-07", 1],
      ["2026-07-09", 1],
      ["2026-07-14", 1],
    ]);
  });
});
