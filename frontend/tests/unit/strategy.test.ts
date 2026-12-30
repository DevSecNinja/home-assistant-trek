import { describe, expect, it } from "vitest";
import { generateDashboard, TrekDashboardStrategy } from "../../src/strategy";
import { APIKEY, createHass, OAUTH } from "../fixtures/hass";

describe("dashboard strategy", () => {
  it("generates a single TREK view with all sections for an OAuth account", async () => {
    const dashboard = await TrekDashboardStrategy.generate(
      { type: "custom:trek" },
      createHass(),
    );
    expect(dashboard.views).toHaveLength(1);
    const view = dashboard.views[0] as {
      path: string;
      sections: { cards: { type: string; device?: string }[] }[];
    };
    expect(view.path).toBe("trek");
    expect(view.sections.map((s) => s.cards.map((c) => c.type))).toEqual([
      ["heading", "custom:trek-trip-card", "custom:trek-bookings-card"],
      ["heading", "map"],
      ["heading", "custom:trek-packing-card"],
      ["heading", "custom:trek-stats-card"],
      ["heading", "calendar"],
    ]);
    expect(view.sections[0]!.cards[1]!.device).toBe(OAUTH.device);
    expect(view).toMatchObject({ icon: "mdi:bag-suitcase" });
    // The built-in map card shows the trip's geo_location entities.
    expect(view.sections[1]!.cards[1]).toMatchObject({
      geo_location_sources: [
        { source: "trek", label_mode: "icon" },
        { source: "trek_transport", label_mode: "icon", focus: false },
      ],
    });
    // Section headings replace the packing and statistics card titles.
    expect(view.sections[2]!.cards[1]).toMatchObject({ title: "" });
    expect(view.sections[3]!.cards[1]).toMatchObject({ title: "" });
  });

  it("adds a view per account, leaving packing out for API-key accounts", async () => {
    const hass = createHass({ accounts: ["oauth", "apikey"], language: "nl" });
    const dashboard = await generateDashboard({ type: "custom:trek" }, hass);
    expect(dashboard.title).toBe("Reizen");
    expect(dashboard.views.map((v) => [v.title, v.path])).toEqual([
      ["TREK admin", "trek-admin-1"],
      ["TREK demo", "trek-demo-2"],
    ]);
    // Without an icon the tabs show the account names.
    expect(dashboard.views.some((v) => "icon" in v)).toBe(false);
    const demo = dashboard.views[1] as {
      sections: { cards: { type: string }[] }[];
    };
    expect(
      demo.sections.flatMap((s) => s.cards.map((c) => c.type)),
    ).not.toContain("custom:trek-packing-card");
  });

  it("limits the dashboard to the configured device or entry", async () => {
    const hass = createHass({ accounts: ["oauth", "apikey"] });
    const byDevice = await generateDashboard(
      { type: "custom:trek", device: APIKEY.device },
      hass,
    );
    expect(byDevice.views.map((v) => v.title)).toEqual(["Travel"]);
    const byEntry = await generateDashboard(
      { type: "custom:trek", entry: OAUTH.entry },
      hass,
    );
    expect(byEntry.views).toHaveLength(1);
  });

  it("explains how to set up TREK when there are no accounts", async () => {
    const dashboard = await generateDashboard(
      { type: "custom:trek" },
      createHass({ accounts: [] }),
    );
    expect(dashboard.views[0]).toMatchObject({
      cards: [
        {
          type: "markdown",
          content: expect.stringContaining("Add the TREK integration"),
        },
      ],
    });
  });

  it("uses the entry and a generic path for accounts without a device or calendar", async () => {
    const hass = createHass({
      accounts: ["oauth", "apikey"],
      registryDenied: false,
    });
    const registry = (await hass.callWS({
      type: "config/entity_registry/list",
    })) as {
      device_id?: string | null;
      unique_id: string;
    }[];
    for (const entry of registry) entry.device_id = null;
    hass.devices = {};
    const dashboard = await generateDashboard(
      { type: "custom:trek" },
      { ...hass, entities: {} },
    );
    const view = dashboard.views[0] as {
      path: string;
      sections: { cards: { entry?: string; type: string }[] }[];
    };
    expect(view.sections[0]!.cards[1]!.entry).toBe(APIKEY.entry);
    expect(view.path).toBe("01apikeyentry-1");
    const noCalendar = registry.filter((e) => !e.unique_id.endsWith("_trips"));
    const generic = await generateDashboard(
      { type: "custom:trek" },
      { ...hass, entities: {}, callWS: async <T>() => noCalendar as T },
    );
    const cards = (
      generic.views[0] as { sections: { cards: { type: string }[] }[] }
    ).sections.flatMap((s) => s.cards.map((c) => c.type));
    expect(cards).not.toContain("calendar");
    expect(cards).not.toContain("custom:trek-bookings-card");
  });
});
