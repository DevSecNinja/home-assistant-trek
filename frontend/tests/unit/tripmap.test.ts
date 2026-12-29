import { describe, expect, it } from "vitest";
import {
  dayColor,
  DAY_COLORS,
  fade,
  IDEA_COLOR,
  mapLayers,
  parseTripMap,
  STAY_COLOR,
} from "../../src/tripmap";
import { APIKEY, OAUTH, TRIP_MAP } from "../fixtures/hass";

const ALL = { showIdeas: true, showTransport: true };

describe("trip map events", () => {
  it("keeps a valid event as it is", () => {
    const map = parseTripMap(TRIP_MAP[OAUTH.entry]);
    expect(map).toMatchObject({
      status: "current",
      today: 2,
      trip: { id: 7, title: "Summer in Portugal", start_date: "2026-07-01" },
      transport_available: true,
    });
    expect(map.days.map((d) => d.places.length)).toEqual([2, 2, 0]);
    expect(map.transport[0]).toMatchObject({
      type: "flight",
      points: [{ code: "AMS" }, { code: "LIS" }],
    });
    expect(map.stays[0]).toMatchObject({ check_in: "15:00" });
    expect(map.ideas[0]).toMatchObject({ category: "Day trip" });
  });

  it("drops malformed parts and places without valid coordinates", () => {
    expect(parseTripMap(null)).toEqual({
      status: "none",
      trip: null,
      today: null,
      days: [],
      ideas: [],
      stays: [],
      transport: [],
      transport_available: true,
    });
    const map = parseTripMap({
      status: "upcoming",
      trip: { id: { bad: true }, title: 5, url: "" },
      today: 1.5,
      days: [
        "junk",
        {
          places: [
            { name: "No coordinates" },
            { name: "Out of range", lat: 91, lng: 0 },
            { name: "Not finite", lat: Number.NaN, lng: 0 },
            { lat: 1, lng: 2, time: " ", category: 3 },
          ],
        },
      ],
      ideas: [{ name: "Nowhere" }, { name: "Here", lat: 0, lng: 0 }],
      stays: { not: "a list" },
      transport: [{ type: "Hovercraft", points: [{ lat: 0, lng: 181 }] }],
      transport_available: false,
    });
    expect(map.trip).toEqual({
      id: "",
      title: "",
      start_date: null,
      end_date: null,
      url: null,
    });
    expect(map.today).toBeNull();
    expect(map.days).toEqual([
      {
        day_number: 1,
        date: null,
        title: null,
        places: [
          {
            name: "",
            lat: 1,
            lng: 2,
            time: null,
            end_time: null,
            category: null,
            address: null,
          },
        ],
      },
    ]);
    expect(map.ideas.map((i) => i.name)).toEqual(["Here"]);
    expect(map.stays).toEqual([]);
    expect(map.transport).toEqual([
      { title: "", type: "other", start: null, end: null, points: [] },
    ]);
    expect(map.transport_available).toBe(false);
  });

  it("has no trip without a current or upcoming one", () => {
    const map = parseTripMap({ status: "none", trip: { id: 1, title: "x" } });
    expect(map.trip).toBeNull();
    expect(parseTripMap({ status: "current", trip: { id: "a" } }).trip).toEqual(
      expect.objectContaining({ id: "a" }),
    );
  });
});

describe("map layers", () => {
  it("numbers places per day, fades other days and draws today last", () => {
    const layers = mapLayers(parseTripMap(TRIP_MAP[OAUTH.entry]), ALL);
    expect(layers.markers.map((m) => m.id)).toEqual([
      "idea-0",
      "transport-0-0",
      "transport-0-1",
      "stay-0",
      "place-1-0",
      "place-1-1",
      "place-2-0",
      "place-2-1",
    ]);
    const [day1] = layers.markers.filter((m) => m.id === "place-1-1");
    expect(day1).toMatchObject({
      label: "2",
      color: DAY_COLORS[0],
      faded: true,
      today: false,
    });
    expect(layers.markers.at(-1)).toMatchObject({
      label: "2",
      color: DAY_COLORS[1],
      faded: false,
      today: true,
    });
    expect(layers.markers[0]).toMatchObject({
      color: IDEA_COLOR,
      icon: "mdi:lightbulb-outline",
    });
    expect(layers.markers[1]).toMatchObject({
      icon: "mdi:airplane",
      name: "Amsterdam Schiphol (AMS)",
    });
    expect(layers.markers[3]).toMatchObject({
      color: STAY_COLOR,
      icon: "mdi:bed",
    });
    expect(layers.lines.map((l) => [l.id, l.color])).toEqual([
      ["transport-0", "#546e7a"],
      ["day-1", fade(DAY_COLORS[0]!, 0.35)],
      ["day-2", DAY_COLORS[1]],
    ]);
    expect(layers.lines[0]!.points.map((p) => p.date)).toEqual([
      "2026-07-01T05:30:00+00:00",
      "2026-07-01T08:30:00+00:00",
    ]);
    expect(layers.lines[2]!.points[0]).toEqual({
      lat: 38.6916,
      lng: -9.216,
      date: "2026-07-02",
      time: "09:00",
    });
    // The itinerary and stays decide the view, not the flight from home.
    expect(layers.bounds).toHaveLength(5);
    expect(layers.days).toEqual([
      { day_number: 1, color: DAY_COLORS[0], today: false },
      { day_number: 2, color: DAY_COLORS[1], today: true },
    ]);
  });

  it("hides ideas and transport unless asked, and fades nothing before the trip", () => {
    const current = mapLayers(parseTripMap(TRIP_MAP[OAUTH.entry]), {
      showIdeas: false,
      showTransport: false,
    });
    expect(current.markers.some((m) => m.kind === "idea")).toBe(false);
    expect(current.markers.some((m) => m.kind === "transport")).toBe(false);
    expect(current.lines.map((l) => l.id)).toEqual(["day-1", "day-2"]);
    const upcoming = mapLayers(parseTripMap(TRIP_MAP[APIKEY.entry]), ALL);
    expect(upcoming.markers).toHaveLength(1);
    expect(upcoming.markers[0]).toMatchObject({ faded: false, today: false });
    // One place draws no line.
    expect(upcoming.lines).toEqual([]);
  });

  it("fits to everything shown when there are no places or stays", () => {
    const layers = mapLayers(
      parseTripMap({
        status: "upcoming",
        trip: { id: 1, title: "Plans", start_date: "2026-08-01" },
        ideas: [{ name: "Idea", lat: 1, lng: 1 }],
        transport: [
          {
            title: "Train",
            type: "train",
            start: null,
            end: "2026-08-02T10:00:00Z",
            points: [
              { name: "A", lat: 2, lng: 2 },
              { name: "B", lat: 3, lng: 3 },
              { name: "C", lat: 4, lng: 4 },
            ],
          },
          {
            title: "Ferry",
            type: "ferry",
            points: [{ name: "D", lat: 5, lng: 5 }],
          },
          { title: "Bus", type: "bus", points: [] },
        ],
      }),
      ALL,
    );
    expect(layers.bounds).toHaveLength(5);
    expect(layers.lines).toHaveLength(1);
    expect(layers.lines[0]!.points.map((p) => p.date)).toEqual([
      "2026-08-02T10:00:00Z",
      "2026-08-02T10:00:00Z",
      "2026-08-02T10:00:00Z",
    ]);
    const undated = mapLayers(
      parseTripMap({
        status: "upcoming",
        trip: { id: 1, title: "Plans", start_date: "2026-08-01" },
        days: [
          {
            day_number: 1,
            places: [
              { name: "A", lat: 1, lng: 1 },
              { name: "B", lat: 2, lng: 2 },
            ],
          },
        ],
        transport: [
          {
            title: "Car",
            type: "car",
            points: [
              { name: "A", lat: 1, lng: 1 },
              { name: "B", lat: 2, lng: 2 },
            ],
          },
        ],
      }),
      ALL,
    );
    expect(undated.lines.flatMap((l) => l.points.map((p) => p.date))).toEqual([
      "2026-08-01",
      "2026-08-01",
      "2026-08-01",
      "2026-08-01",
    ]);
  });

  it("repeats the day palette and fades colours", () => {
    expect(dayColor(1)).toBe(DAY_COLORS[0]);
    expect(dayColor(DAY_COLORS.length + 2)).toBe(DAY_COLORS[1]);
    expect(dayColor(0)).toBe(DAY_COLORS.at(-1));
    expect(fade("#102030", 0.5)).toBe("rgba(16, 32, 48, 0.5)");
  });
});
