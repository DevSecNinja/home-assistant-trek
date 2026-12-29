import { normaliseType, typeIcon } from "./model";

/**
 * The `trek/trip_map/subscribe` event of the integration: the current trip, or
 * else the next one, with the coordinates the map card draws.
 */
export interface TripMapPlace {
  name: string;
  lat: number;
  lng: number;
  time: string | null;
  end_time: string | null;
  category: string | null;
  address: string | null;
}

export interface TripMapDay {
  day_number: number;
  date: string | null;
  title: string | null;
  places: TripMapPlace[];
}

export interface TripMapIdea {
  name: string;
  lat: number;
  lng: number;
  category: string | null;
  address: string | null;
}

export interface TripMapStay {
  name: string;
  lat: number;
  lng: number;
  address: string | null;
  start_date: string | null;
  end_date: string | null;
  check_in: string | null;
  check_out: string | null;
}

export interface TripMapPoint {
  name: string;
  code: string | null;
  lat: number;
  lng: number;
}

export interface TripMapTransport {
  title: string;
  type: string;
  start: string | null;
  end: string | null;
  points: TripMapPoint[];
}

export interface TripMapTrip {
  id: number | string;
  title: string;
  start_date: string | null;
  end_date: string | null;
  url: string | null;
}

export interface TripMap {
  status: "current" | "upcoming" | "none";
  trip: TripMapTrip | null;
  today: number | null;
  days: TripMapDay[];
  ideas: TripMapIdea[];
  stays: TripMapStay[];
  transport: TripMapTransport[];
  transport_available: boolean;
}

type Raw = Record<string, unknown>;

function record(value: unknown): Raw | undefined {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Raw)
    : undefined;
}

function list(value: unknown): Raw[] {
  return Array.isArray(value)
    ? value.map(record).filter((item): item is Raw => item !== undefined)
    : [];
}

function text(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

function located(item: Raw): { lat: number; lng: number } | undefined {
  const { lat, lng } = item;
  return typeof lat === "number" &&
    typeof lng === "number" &&
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    Math.abs(lat) <= 90 &&
    Math.abs(lng) <= 180
    ? { lat, lng }
    : undefined;
}

/** Validate an event; anything malformed is dropped rather than thrown. */
export function parseTripMap(value: unknown): TripMap {
  const raw = record(value) ?? {};
  const status =
    raw.status === "current" || raw.status === "upcoming" ? raw.status : "none";
  const trip = record(raw.trip);
  const today = raw.today;
  const name = (item: Raw) => text(item.name) ?? "";
  return {
    status,
    trip:
      trip && status !== "none"
        ? {
            id:
              typeof trip.id === "number" || typeof trip.id === "string"
                ? trip.id
                : "",
            title: text(trip.title) ?? "",
            start_date: text(trip.start_date),
            end_date: text(trip.end_date),
            url: text(trip.url),
          }
        : null,
    today: typeof today === "number" && Number.isInteger(today) ? today : null,
    days: list(raw.days).map((day, index) => ({
      day_number:
        typeof day.day_number === "number" ? day.day_number : index + 1,
      date: text(day.date),
      title: text(day.title),
      places: list(day.places).flatMap((place) => {
        const at = located(place);
        return at
          ? [
              {
                name: name(place),
                ...at,
                time: text(place.time),
                end_time: text(place.end_time),
                category: text(place.category),
                address: text(place.address),
              },
            ]
          : [];
      }),
    })),
    ideas: list(raw.ideas).flatMap((idea) => {
      const at = located(idea);
      return at
        ? [
            {
              name: name(idea),
              ...at,
              category: text(idea.category),
              address: text(idea.address),
            },
          ]
        : [];
    }),
    stays: list(raw.stays).flatMap((stay) => {
      const at = located(stay);
      return at
        ? [
            {
              name: name(stay),
              ...at,
              address: text(stay.address),
              start_date: text(stay.start_date),
              end_date: text(stay.end_date),
              check_in: text(stay.check_in),
              check_out: text(stay.check_out),
            },
          ]
        : [];
    }),
    transport: list(raw.transport).map((item) => ({
      title: text(item.title) ?? "",
      type: normaliseType(item.type),
      start: text(item.start),
      end: text(item.end),
      points: list(item.points).flatMap((point) => {
        const at = located(point);
        return at ? [{ name: name(point), code: text(point.code), ...at }] : [];
      }),
    })),
    transport_available: raw.transport_available !== false,
  };
}

// Distinct on light and dark maps; a trip longer than the palette repeats it.
export const DAY_COLORS = [
  "#e53935",
  "#1e88e5",
  "#43a047",
  "#fb8c00",
  "#8e24aa",
  "#00acc1",
  "#d81b60",
  "#6d4c41",
  "#3949ab",
  "#7cb342",
];
export const STAY_COLOR = "#263238";
export const IDEA_COLOR = "#9e9e9e";
export const TRANSPORT_COLOR = "#546e7a";

export function dayColor(dayNumber: number): string {
  const index =
    (((dayNumber - 1) % DAY_COLORS.length) + DAY_COLORS.length) %
    DAY_COLORS.length;
  return DAY_COLORS[index]!;
}

/** A `#rrggbb` colour with an alpha, for faded lines on the map. */
export function fade(color: string, alpha: number): string {
  const value = Number.parseInt(color.slice(1), 16);
  return `rgba(${(value >> 16) & 255}, ${(value >> 8) & 255}, ${value & 255}, ${alpha})`;
}

export type MarkerKind = "place" | "stay" | "idea" | "transport";

export interface MapMarker {
  id: string;
  kind: MarkerKind;
  lat: number;
  lng: number;
  color: string;
  /** Visiting order within the day, for place markers. */
  label?: string;
  icon?: string;
  name: string;
  /** Another day than today on a current trip. */
  faded: boolean;
  today: boolean;
  day?: TripMapDay;
  place?: TripMapPlace;
  stay?: TripMapStay;
  idea?: TripMapIdea;
  transport?: TripMapTransport;
  point?: TripMapPoint;
}

export interface MapLinePoint {
  lat: number;
  lng: number;
  /** Date and time of the point, for the tooltip of the line. */
  date: string | null;
  time: string | null;
}

export interface MapLine {
  id: string;
  kind: "day" | "transport";
  color: string;
  faded: boolean;
  points: MapLinePoint[];
  day?: TripMapDay;
  transport?: TripMapTransport;
}

export interface MapLayers {
  markers: MapMarker[];
  lines: MapLine[];
  /** Points to fit the view to: the itinerary and stays, else everything. */
  bounds: [number, number][];
  /** Days with places on the map, for the legend. */
  days: { day_number: number; color: string; today: boolean }[];
}

export interface LayerOptions {
  showIdeas: boolean;
  showTransport: boolean;
}

export const FADED_ALPHA = 0.35;

/** Markers and lines of the trip, in drawing order: today's places last. */
export function mapLayers(map: TripMap, options: LayerOptions): MapLayers {
  const markers: MapMarker[] = [];
  const lines: MapLine[] = [];
  const legend: MapLayers["days"] = [];
  const todayMarkers: MapMarker[] = [];
  const tripStart = map.trip?.start_date ?? null;

  if (options.showIdeas) {
    map.ideas.forEach((idea, index) => {
      markers.push({
        id: `idea-${index}`,
        kind: "idea",
        lat: idea.lat,
        lng: idea.lng,
        color: IDEA_COLOR,
        icon: "mdi:lightbulb-outline",
        name: idea.name,
        faded: false,
        today: false,
        idea,
      });
    });
  }

  if (options.showTransport) {
    map.transport.forEach((transport, index) => {
      if (!transport.points.length) return;
      const last = transport.points.length - 1;
      transport.points.forEach((point, pointIndex) => {
        markers.push({
          id: `transport-${index}-${pointIndex}`,
          kind: "transport",
          lat: point.lat,
          lng: point.lng,
          color: TRANSPORT_COLOR,
          icon: typeIcon(transport.type),
          name: point.code ? `${point.name} (${point.code})` : point.name,
          faded: false,
          today: false,
          transport,
          point,
        });
      });
      if (last > 0) {
        lines.push({
          id: `transport-${index}`,
          kind: "transport",
          color: TRANSPORT_COLOR,
          faded: false,
          transport,
          points: transport.points.map((point, pointIndex) => ({
            lat: point.lat,
            lng: point.lng,
            date:
              (pointIndex === last ? transport.end : transport.start) ??
              transport.start ??
              transport.end ??
              tripStart,
            time: null,
          })),
        });
      }
    });
  }

  map.stays.forEach((stay, index) => {
    markers.push({
      id: `stay-${index}`,
      kind: "stay",
      lat: stay.lat,
      lng: stay.lng,
      color: STAY_COLOR,
      icon: "mdi:bed",
      name: stay.name,
      faded: false,
      today: false,
      stay,
    });
  });

  for (const day of map.days) {
    if (!day.places.length) continue;
    const color = dayColor(day.day_number);
    const today = map.today !== null && day.day_number === map.today;
    const faded = map.today !== null && !today;
    legend.push({ day_number: day.day_number, color, today });
    day.places.forEach((place, index) => {
      (today ? todayMarkers : markers).push({
        id: `place-${day.day_number}-${index}`,
        kind: "place",
        lat: place.lat,
        lng: place.lng,
        color,
        label: String(index + 1),
        name: place.name,
        faded,
        today,
        day,
        place,
      });
    });
    if (day.places.length > 1) {
      lines.push({
        id: `day-${day.day_number}`,
        kind: "day",
        color: faded ? fade(color, FADED_ALPHA) : color,
        faded,
        day,
        points: day.places.map((place) => ({
          lat: place.lat,
          lng: place.lng,
          date: day.date ?? tripStart,
          time: place.time,
        })),
      });
    }
  }
  markers.push(...todayMarkers);

  const trip = markers.filter((m) => m.kind === "place" || m.kind === "stay");
  const bounds = (trip.length ? trip : markers).map(
    (m) => [m.lat, m.lng] as [number, number],
  );
  return { markers, lines, bounds, days: legend };
}
