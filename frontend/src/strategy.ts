import { strings } from "./localize";
import { trekAccounts, type TrekAccount } from "./registry";
import type { HomeAssistant, LovelaceCardConfig } from "./types";

export interface TrekStrategyConfig {
  type: string;
  device?: string;
  entry?: string;
}

function target(account: TrekAccount) {
  return account.deviceId
    ? { device: account.deviceId }
    : { entry: account.entryId };
}

function heading(text: string, icon: string): LovelaceCardConfig {
  return { type: "heading", heading: text, icon };
}

function slug(value: string, index: number): string {
  const base = value
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return base ? `${base}-${index + 1}` : `trek-${index + 1}`;
}

/** One sections view for a TREK account, built from the TREK cards. */
export function accountView(
  hass: HomeAssistant,
  account: TrekAccount,
  index: number,
  single: boolean,
) {
  const s = strings(hass);
  const card = (type: string, extra: Partial<LovelaceCardConfig> = {}) => ({
    type: `custom:${type}`,
    ...target(account),
    ...extra,
  });
  const sections: { type: "grid"; cards: LovelaceCardConfig[] }[] = [
    {
      type: "grid",
      cards: [
        heading(s.tripTitle, "mdi:bag-suitcase"),
        card("trek-trip-card"),
        ...(account.entities.trips ? [card("trek-bookings-card")] : []),
      ],
    },
    {
      type: "grid",
      cards: [
        heading(s.map, "mdi:map"),
        // Home Assistant's map card shows the trip's geo_location entities.
        // It filters by source only, so every TREK account shares the map.
        // Pins show their icon, and far away airports stay out of the zoom.
        {
          type: "map",
          geo_location_sources: [
            { source: "trek", label_mode: "icon" },
            { source: "trek_transport", label_mode: "icon", focus: false },
          ],
          auto_fit: true,
          grid_options: { columns: "full" },
        },
      ],
    },
  ];
  const extras = [
    "packing_progress",
    "open_todos",
    "packing",
    "todos",
  ] as const;
  if (extras.some((key) => account.entities[key])) {
    sections.push({
      type: "grid",
      cards: [
        heading(s.packingTitle, "mdi:bag-checked"),
        // The section heading already names the card.
        card("trek-packing-card", { title: "" }),
      ],
    });
  }
  sections.push({
    type: "grid",
    cards: [
      heading(s.statistics, "mdi:earth"),
      card("trek-stats-card", { title: "" }),
    ],
  });
  if (account.entities.trips) {
    sections.push({
      type: "grid",
      cards: [
        heading(s.calendar, "mdi:calendar"),
        {
          type: "calendar",
          entities: [account.entities.trips],
          initial_view: "listWeek",
          grid_options: { columns: "full" },
        },
      ],
    });
  }
  return {
    title: single ? s.dashboardTitle : account.name,
    path: single ? "trek" : slug(account.name, index),
    // Tabs show only the icon when a view has one, so leave it out when the
    // account names have to tell the views apart.
    ...(single ? { icon: "mdi:bag-suitcase" } : {}),
    type: "sections",
    max_columns: 3,
    sections,
  };
}

/**
 * Generate the dashboard for `strategy: {type: custom:trek}`: one view per TREK
 * account (config entry), found through the entity registry.
 */
export async function generateDashboard(
  config: TrekStrategyConfig,
  hass: HomeAssistant,
) {
  const s = strings(hass);
  const accounts = (await trekAccounts(hass)).filter(
    (account) =>
      (!config.device || account.deviceId === config.device) &&
      (!config.entry || account.entryId === config.entry),
  );
  if (!accounts.length) {
    return {
      title: s.dashboardTitle,
      views: [
        {
          title: s.dashboardTitle,
          path: "trek",
          cards: [{ type: "markdown", content: s.noAccount }],
        },
      ],
    };
  }
  return {
    title: s.dashboardTitle,
    views: accounts.map((account, index) =>
      accountView(hass, account, index, accounts.length === 1),
    ),
  };
}

export class TrekDashboardStrategy extends HTMLElement {
  static async generate(config: TrekStrategyConfig, hass: HomeAssistant) {
    return generateDashboard(config, hass);
  }
}
