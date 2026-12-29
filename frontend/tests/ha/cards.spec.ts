import { readFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";

// Live checks against a real Home Assistant with the integration loaded and
// two TREK entries (an OAuth machine client and an API key), prepared by
// tests/e2e/cards.py. Run through `tests/e2e/run.sh cards-test`.
interface CardsState {
  ha_url: string;
  home_assistant: { token: string };
  devices: { oauth: string; api_key: string };
  entries: { oauth: string; api_key: string };
}

const statePath = process.env.TREK_CARDS_E2E_STATE;
test.skip(!statePath, "TREK_CARDS_E2E_STATE is not set; use run.sh cards-test");
const state: CardsState = statePath
  ? JSON.parse(readFileSync(statePath, "utf8"))
  : ({} as CardsState);
const evidence = process.env.TREK_CARDS_E2E_EVIDENCE;
const HA = state.ha_url;

interface HassState {
  entity_id: string;
  state: string;
  attributes: Record<string, unknown>;
}

async function login(page: Page, scheme: "light" | "dark", language = "en") {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  await page.emulateMedia({ colorScheme: scheme });
  await page.addInitScript(
    ({ url, token, lang }) => {
      localStorage.setItem(
        "hassTokens",
        JSON.stringify({
          access_token: token,
          token_type: "Bearer",
          expires_in: 315360000,
          refresh_token: "",
          hassUrl: url,
          clientId: `${url}/`,
          expires: Date.now() + 315360000000,
        }),
      );
      localStorage.setItem("selectedLanguage", JSON.stringify(lang));
    },
    { url: HA, token: state.home_assistant.token, lang: language },
  );
  return errors;
}

async function entities(page: Page, entry: string) {
  const headers = { Authorization: `Bearer ${state.home_assistant.token}` };
  const states = (await (
    await page.request.get(`${HA}/api/states`, { headers })
  ).json()) as HassState[];
  const byId = new Map(states.map((s) => [s.entity_id, s]));
  const registry = await page.evaluate(async () =>
    (
      document.querySelector("home-assistant") as unknown as {
        hass: { callWS<T>(m: object): Promise<T> };
      }
    ).hass.callWS<
      { entity_id: string; unique_id: string; config_entry_id: string }[]
    >({
      type: "config/entity_registry/list",
    }),
  );
  const result: Record<string, HassState> = {};
  for (const entry_ of registry) {
    if (entry_.config_entry_id !== entry) continue;
    const key = entry_.unique_id.slice(entry.length + 1);
    const value = byId.get(entry_.entity_id);
    if (value) result[key] = value;
  }
  return result;
}

async function shot(page: Page, name: string, fullPage = true) {
  if (!evidence) return;
  mkdirSync(evidence, { recursive: true });
  await page.screenshot({
    path: join(evidence, `${name}.png`),
    fullPage,
  });
}

function number(value: string) {
  return new Intl.NumberFormat("en", { maximumFractionDigits: 0 }).format(
    Number(value),
  );
}

async function settle(page: Page) {
  // The map's tile requests can keep the network busy, so networkidle is a
  // bounded, best-effort wait (tiles stay in the screenshots when they
  // load); readiness comes from the rendered page.
  await page
    .waitForLoadState("networkidle", { timeout: 10_000 })
    .catch(() => undefined);
  // Every TREK card has rendered past its "Loading TREK…" message.
  await page.waitForFunction(() => {
    const cards: Element[] = [];
    const walk = (root: ParentNode) => {
      for (const el of root.querySelectorAll("*")) {
        if (/^TREK-.+-CARD$/.test(el.tagName)) cards.push(el);
        if (el.shadowRoot) walk(el.shadowRoot);
      }
    };
    walk(document);
    return (
      cards.length > 0 &&
      cards.every((card) => {
        const root = card.shadowRoot;
        if (!root?.querySelector("ha-card")) return false;
        return ![...root.querySelectorAll("p.message ha-icon")].some(
          (icon) =>
            (icon as Element & { icon?: string }).icon === "mdi:timer-sand",
        );
      })
    );
  });
  const map = page.locator("hui-map-card");
  if (await map.count()) {
    // The map engine (MapLibre, or the Leaflet fallback) is up and has
    // drawn the trip's points.
    await map
      .locator(".maplibregl-canvas, .leaflet-container")
      .first()
      .waitFor({ state: "attached", timeout: 30_000 });
    await map
      .locator("ha-entity-marker")
      .first()
      .waitFor({ state: "attached", timeout: 30_000 });
  }
  // Let icons and the last to-do requests render.
  await page.waitForTimeout(1500);
}

for (const scheme of ["light", "dark"] as const) {
  test(`explicit cards show the entity values (${scheme})`, async ({
    page,
  }) => {
    const errors = await login(page, scheme);
    await page.goto(`${HA}/trek-cards/cards`);
    const trip = page.locator("trek-trip-card").first();
    await expect(trip).toBeVisible({ timeout: 30_000 });
    const values = await entities(page, state.entries.oauth);

    const current = values.current_trip?.state;
    const next = values.next_trip?.state;
    const name = current && current !== "unknown" ? current : next;
    expect(name, "the admin has a current or next trip").toBeTruthy();
    await expect(trip).toContainText(name!);
    if (current && current !== "unknown") {
      const day = values.current_trip_day!;
      await expect(trip).toContainText(
        `Day ${day.state} of ${String(day.attributes.days_total)}`,
      );
    }

    const stats = page.locator("trek-stats-card").first();
    for (const [key, label] of [
      ["countries_visited", "Countries"],
      ["total_trips", "Trips"],
    ] as const) {
      const value = values[key]!.state;
      await expect(
        stats.getByRole("button", {
          name: `${number(value)} ${label}`,
          exact: true,
        }),
      ).toBeVisible();
    }
    // Cities and places visited are disabled by default: no state, no tile.
    for (const [key, label] of [
      ["cities_visited", "Cities"],
      ["places_visited", "Places"],
    ] as const) {
      expect(values[key], key).toBeUndefined();
      await expect(
        stats.getByRole("button", { name: new RegExp(` ${label}$`) }),
      ).toHaveCount(0);
    }

    const packing = page.locator("trek-packing-card").first();
    const progress = values.packing_progress!;
    await expect(packing).toContainText(
      `${String(progress.attributes.packed)} of ${String(progress.attributes.total)} packed`,
    );

    const bookings = page.locator("trek-bookings-card");
    await expect(bookings).toContainText("Upcoming bookings");
    await expect(bookings.locator("li, .message").first()).toBeVisible();

    // The API-key entry has no packing list or to-dos.
    await expect(page.locator("trek-packing-card").nth(1)).toContainText(
      "OAuth",
    );
    await expect(page.locator("trek-trip-card").nth(1)).toContainText(
      "API key entry",
    );

    await settle(page);
    await shot(page, `ha-cards-${scheme}`);
    expect(errors).toEqual([]);
  });

  test(`the strategy dashboard renders a view per TREK account (${scheme})`, async ({
    page,
  }) => {
    const errors = await login(page, scheme);
    await page.goto(`${HA}/trek-strategy`);
    await expect(page.locator("trek-trip-card").first()).toBeVisible({
      timeout: 30_000,
    });
    const tabs = page.locator("ha-tab-group-tab, paper-tab, sl-tab");
    await expect(tabs).toHaveCount(2);
    // Accounts are sorted by name: the API-key entry comes first and has
    // no packing section; the admin's OAuth entry has every section.
    await expect(
      page.locator("hui-heading-card", { hasText: "Statistics" }),
    ).toBeVisible();
    await expect(page.locator("trek-stats-card")).toBeVisible();
    await expect(page.locator("trek-bookings-card")).toBeVisible();
    await expect(page.locator("trek-packing-card")).toHaveCount(0);
    await page.getByRole("tab", { name: "TREK admin" }).click();
    await expect(page.locator("trek-packing-card")).toBeVisible();
    await expect(page.locator("trek-trip-card")).toBeVisible();
    await expect(
      page.locator("hui-heading-card", { hasText: "Packing" }),
    ).toBeVisible();
    await settle(page);
    await shot(page, `ha-strategy-${scheme}`);
    expect(errors).toEqual([]);
  });
}

test("the card editor opens from the dashboard editor", async ({ page }) => {
  const errors = await login(page, "light");
  await page.goto(`${HA}/trek-cards/cards?edit=1`);
  const card = page
    .locator("hui-card-edit-mode", { has: page.locator("trek-stats-card") })
    .first();
  await expect(card).toBeVisible({ timeout: 30_000 });
  await card.click();
  const editor = page.locator("trek-card-editor");
  await expect(editor).toBeVisible({ timeout: 15_000 });
  await expect(editor.getByLabel("TREK account")).toBeVisible();
  const options = await editor.locator("option").allTextContents();
  expect(options.map((o) => o.trim())).toHaveLength(3);
  await expect(editor.locator("input[type=text]")).toHaveAttribute(
    "placeholder",
    "Travel statistics",
  );
  await shot(page, "ha-editor-light", false);
  expect(errors).toEqual([]);
});

test("the cards and strategy are offered in Home Assistant's pickers", async ({
  page,
}) => {
  const errors = await login(page, "light");
  await page.goto(`${HA}/trek-cards/cards`);
  await expect(page.locator("trek-trip-card").first()).toBeVisible({
    timeout: 30_000,
  });
  const pickers = await page.evaluate(() => ({
    cards: (
      window as unknown as { customCards: { type: string }[] }
    ).customCards.map((c) => c.type),
    strategies: (
      window as unknown as { customStrategies: { type: string }[] }
    ).customStrategies.map((s) => s.type),
  }));
  expect(pickers.cards).toEqual(
    expect.arrayContaining([
      "trek-trip-card",
      "trek-bookings-card",
      "trek-stats-card",
      "trek-packing-card",
    ]),
  );
  expect(pickers.strategies).toContain("trek");
  await page.goto(`${HA}/config/lovelace/dashboards`);
  await page.getByRole("button", { name: /add dashboard/i }).click();
  await expect(page.getByText("TREK", { exact: true })).toBeVisible({
    timeout: 15_000,
  });
  await shot(page, "ha-add-dashboard-light", false);
  expect(errors).toEqual([]);
});

test("Dutch strings in Home Assistant", async ({ page }) => {
  const errors = await login(page, "light", "nl");
  await page.goto(`${HA}/trek-cards/cards`);
  await expect(page.locator("trek-stats-card").first()).toContainText(
    "Reisstatistieken",
    {
      timeout: 30_000,
    },
  );
  await expect(page.locator("trek-packing-card").first()).toContainText(
    "ingepakt",
  );
  await settle(page);
  await shot(page, "ha-cards-nl-light");
  expect(errors).toEqual([]);
});
