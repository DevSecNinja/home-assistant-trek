import { TrekBookingsCard } from "./cards/bookings";
import { TrekMapCard } from "./cards/map";
import { TrekPackingCard } from "./cards/packing";
import { TrekStatsCard } from "./cards/stats";
import { TrekTripCard } from "./cards/trip";
import { TrekCardEditor } from "./editor";
import { strings } from "./localize";
import { TrekDashboardStrategy } from "./strategy";

interface CustomCardEntry {
  type: string;
  name: string;
  description: string;
  preview?: boolean;
  documentationURL?: string;
}

interface CustomStrategyEntry {
  type: string;
  strategyType: "dashboard";
  name: string;
  description: string;
  documentationURL?: string;
}

declare global {
  interface Window {
    customCards?: CustomCardEntry[];
    customStrategies?: CustomStrategyEntry[];
  }
}

/**
 * The integration version, from the `?v=<version>-<digest>` query Home
 * Assistant loads the bundle with. Reading it at runtime keeps the version out
 * of the committed bundle, so a version bump alone does not change it.
 */
export function versionFromUrl(url: string): string {
  const value = new URL(url).searchParams.get("v");
  if (!value) return "unknown";
  return /^(.+)-[0-9a-f]{12}$/.exec(value)?.[1] ?? value;
}

export const VERSION = versionFromUrl(import.meta.url);
const DOCS =
  "https://github.com/DevSecNinja/home-assistant-trek/blob/main/docs/dashboard.md";

export const ELEMENTS: [string, CustomElementConstructor][] = [
  ["trek-trip-card", TrekTripCard],
  ["trek-bookings-card", TrekBookingsCard],
  ["trek-stats-card", TrekStatsCard],
  ["trek-packing-card", TrekPackingCard],
  ["trek-map-card", TrekMapCard],
  ["trek-card-editor", TrekCardEditor],
  ["ll-strategy-dashboard-trek", TrekDashboardStrategy],
];

const CARDS: CustomCardEntry[] = [
  {
    type: "trek-trip-card",
    name: "TREK trip",
    description:
      "The current trip, or else the next one, with a countdown and the next booking.",
  },
  {
    type: "trek-bookings-card",
    name: "TREK bookings",
    description:
      "Timeline of upcoming flights, trains, hotels and other bookings.",
  },
  {
    type: "trek-stats-card",
    name: "TREK statistics",
    description: "Countries, cities, places, days and distance travelled.",
  },
  {
    type: "trek-packing-card",
    name: "TREK packing",
    description: "Packing and to-do progress of the trip, with the open items.",
  },
  {
    type: "trek-map-card",
    name: "TREK trip map",
    description:
      "The current or next trip on a map: places per day, routes, hotels and transport.",
  },
];

/** Define the elements and add the cards and strategy to Home Assistant's pickers. */
export function register(target: Window = window): void {
  for (const [name, element] of ELEMENTS) {
    if (!customElements.get(name)) customElements.define(name, element);
  }
  const cards = (target.customCards ??= []);
  for (const card of CARDS) {
    if (!cards.some((entry) => entry.type === card.type)) {
      cards.push({ ...card, preview: true, documentationURL: DOCS });
    }
  }
  const s = strings();
  const strategies = (target.customStrategies ??= []);
  if (!strategies.some((entry) => entry.type === "trek")) {
    strategies.push({
      type: "trek",
      strategyType: "dashboard",
      name: s.strategyName,
      description: s.strategyDescription,
      documentationURL: DOCS,
    });
  }
}

register();
console.info(
  `%c TREK-CARDS %c ${VERSION} `,
  "color: white; background: #0f766e; font-weight: 700",
  "",
);
