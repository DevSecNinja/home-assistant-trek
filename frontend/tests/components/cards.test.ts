import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { APIKEY, createHass, OAUTH } from "../fixtures/hass";
import { mount, settle, text } from "./helpers";

beforeEach(() => {
  vi.useFakeTimers({
    shouldAdvanceTime: true,
    toFake: ["Date", "setInterval", "clearInterval"],
  });
  vi.setSystemTime(new Date("2026-07-05T10:00:00+02:00"));
});

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

describe("trek-trip-card", () => {
  it("shows the current trip with progress and the next booking", async () => {
    const card = await mount("trek-trip-card", {}, createHass());
    const content = text(card);
    expect(content).toContain("Current trip");
    expect(content).toContain("Summer in Portugal");
    expect(content).toContain("Day 5 of 14");
    expect(content).toContain("Lisbon to Porto");
    expect(content).toContain("Train");
    expect(content).toContain("in 23 hours");
    expect(content).toContain("€2,450");
    // Date and time sit on separate unbroken lines, without this year's year.
    const departure = card.shadowRoot!.querySelector("dd")!;
    expect(
      [...departure.querySelectorAll("span")].map((e) => e.textContent),
    ).toEqual(["Jul 1", "07:30"]);
    const bar = card.shadowRoot!.querySelector('[role="progressbar"]')!;
    expect(bar.getAttribute("aria-valuenow")).toBe("5");
    // The trip card has no header unless a title is set.
    expect(card.shadowRoot!.querySelector("h2")).toBeNull();
  });

  it("counts down to the next trip, in Dutch", async () => {
    const card = await mount(
      "trek-trip-card",
      { title: "Reis" },
      createHass({ trip: "upcoming", language: "nl" }),
    );
    expect(text(card)).toContain("Volgende reis");
    expect(text(card)).toContain("Over 3 dagen");
    expect(card.shadowRoot!.querySelector("h2")!.textContent).toContain("Reis");
    const tomorrow = createHass({ trip: "upcoming" });
    tomorrow.states["sensor.trek_admin_days_until_next_trip"]!.state = "1";
    expect(text(await mount("trek-trip-card", {}, tomorrow))).toContain(
      "Tomorrow",
    );
    tomorrow.states["sensor.trek_admin_days_until_next_trip"]!.state = "0";
    expect(text(await mount("trek-trip-card", {}, tomorrow))).toContain(
      "Today",
    );
    tomorrow.states["sensor.trek_admin_days_until_next_trip"]!.state =
      "unknown";
    expect(text(await mount("trek-trip-card", {}, tomorrow))).not.toContain(
      "Today",
    );
  });

  it("shows a hint without trips and when TREK is unavailable", async () => {
    const none = createHass({ trip: "none" });
    expect(text(await mount("trek-trip-card", {}, none))).toContain(
      "No trips planned",
    );
    expect(text(await mount("trek-trip-card", {}, none))).toContain(
      "40 days since Spring in Rome",
    );
    none.states["sensor.trek_admin_last_trip"]!.state = "unknown";
    expect(text(await mount("trek-trip-card", {}, none))).not.toContain(
      "since",
    );
    expect(
      text(
        await mount("trek-trip-card", {}, createHass({ unavailable: true })),
      ),
    ).toContain("TREK is unavailable");
  });

  it("renders a current trip without a day total", async () => {
    const hass = createHass();
    hass.states["sensor.trek_admin_current_trip_day"]!.attributes = {};
    for (const key of ["trip_departure", "trip_return", "trip_budget"]) {
      hass.states[`sensor.trek_admin_${key}`]!.state = "unknown";
    }
    delete hass.states["sensor.trek_admin_next_reservation"]!.attributes
      .location;
    const card = await mount("trek-trip-card", {}, hass);
    expect(card.shadowRoot!.querySelector('[role="progressbar"]')).toBeNull();
    expect(card.shadowRoot!.querySelector("dl")).toBeNull();
    expect(text(card)).not.toContain("Apolónia");
  });

  it("asks to choose between accounts and reports a removed one", async () => {
    const both = createHass({ accounts: ["oauth", "apikey"] });
    expect(text(await mount("trek-trip-card", {}, both))).toContain(
      "Choose one",
    );
    expect(
      text(await mount("trek-trip-card", { device: "gone" }, both)),
    ).toContain("no longer exists");
    expect(
      text(await mount("trek-trip-card", {}, createHass({ accounts: [] }))),
    ).toContain("No TREK account");
    const demo = await mount("trek-trip-card", { device: APIKEY.device }, both);
    expect(text(demo)).toContain("City break Vienna");
    expect(text(demo)).toContain("In 15 days");
  });

  it("finds its account again when the device registry changes", async () => {
    // Without registry access the entry ID comes from the device registry.
    const hass = createHass({ registryDenied: true });
    const card = await mount(
      "trek-trip-card",
      { entry: OAUTH.entry },
      { ...hass, devices: {} },
    );
    expect(text(card)).toContain("no longer exists");
    card.hass = hass;
    await settle(card);
    expect(text(card)).toContain("Summer in Portugal");
  });

  it("re-renders only when its own entities change and ticks every minute", async () => {
    const hass = createHass();
    const card = await mount("trek-trip-card", {}, hass);
    const update = vi.spyOn(
      card as unknown as { requestUpdate(): void },
      "requestUpdate",
    );
    card.hass = {
      ...hass,
      states: {
        ...hass.states,
        "sensor.other": {
          entity_id: "sensor.other",
          state: "1",
          attributes: {},
        },
      },
    };
    expect(update).not.toHaveBeenCalled();
    card.hass = hass.withStates({ "sensor.trek_admin_current_trip_day": "6" });
    await settle(card);
    expect(text(card)).toContain("Day 6 of 14");
    card.hass = { ...hass, locale: { language: "nl" } };
    await settle(card);
    expect(text(card)).toContain("Huidige reis");
    update.mockClear();
    vi.advanceTimersByTime(60_000);
    expect(update).toHaveBeenCalled();
    card.remove();
  });

  it("validates its configuration and offers an editor and grid size", async () => {
    const card = document.createElement("trek-trip-card") as HTMLElement & {
      setConfig(config: unknown): void;
      getCardSize(): number;
      getGridOptions(): unknown;
    };
    expect(() => card.setConfig(null)).toThrow("Invalid configuration");
    expect(() => card.setConfig({ type: "x", device: 3 })).toThrow(
      '"device" must be a string',
    );
    expect(card.getCardSize()).toBe(4);
    expect(card.getGridOptions()).toEqual({
      columns: 12,
      min_columns: 6,
      rows: "auto",
    });
    const Card = customElements.get("trek-trip-card") as unknown as {
      getConfigElement(): HTMLElement;
      getStubConfig(hass?: unknown): unknown;
    };
    expect(Card.getConfigElement().tagName).toBe("TREK-CARD-EDITOR");
    expect(Card.getStubConfig(createHass())).toEqual({
      type: "custom:trek-trip-card",
    });
    expect(
      Card.getStubConfig(createHass({ accounts: ["oauth", "apikey"] })),
    ).toEqual({
      type: "custom:trek-trip-card",
      device: APIKEY.device,
    });
  });

  it("renders nothing without hass", async () => {
    const card = document.createElement("trek-trip-card") as HTMLElement & {
      setConfig(config: unknown): void;
      updateComplete: Promise<boolean>;
    };
    card.setConfig({ type: "custom:trek-trip-card" });
    document.body.append(card);
    await card.updateComplete;
    expect(text(card)).toBe("");
  });
});

describe("trek-bookings-card", () => {
  it("lists upcoming bookings grouped by day with type labels", async () => {
    const hass = createHass();
    const card = await mount("trek-bookings-card", { max_items: 4 }, hass);
    const content = text(card);
    expect(content).toContain("Upcoming bookings");
    expect(content).toContain("Mon, Jul 6");
    expect(content).toContain("Lisbon to Porto");
    expect(content).toContain("09:15");
    expect(content).toContain("Check-in");
    expect(content).toContain("Casa do Rio");
    expect(content).toContain("All day");
    expect(content).not.toContain("Summer in Portugal");
    expect(content).toContain("and 1 more");
    expect(card.shadowRoot!.querySelectorAll("li")).toHaveLength(4);
    expect(hass.calls.api[0]).toMatch(
      /^calendars\/calendar\.trek_admin_trips\?start=.*&end=/,
    );
    expect((card as unknown as { getCardSize(): number }).getCardSize()).toBe(
      6,
    );
  });

  it("refetches when the calendar changes or the days change, and on a timer", async () => {
    const hass = createHass();
    const card = await mount("trek-bookings-card", {}, hass);
    expect(hass.calls.api).toHaveLength(1);
    card.hass = hass.withStates({ "calendar.trek_admin_trips": "on" });
    await settle(card);
    expect(hass.calls.api).toHaveLength(2);
    card.setConfig({ type: "custom:trek-bookings-card", days: 30 });
    await settle(card);
    expect(hass.calls.api).toHaveLength(3);
    vi.advanceTimersByTime(15 * 60_000);
    await settle(card);
    expect(hass.calls.api).toHaveLength(4);
    card.remove();
    document.body.append(card);
    await settle(card);
    expect(hass.calls.api).toHaveLength(5);
  });

  it("shows empty, error and missing calendar states", async () => {
    const empty = createHass({ accounts: ["apikey"] });
    expect(
      text(await mount("trek-bookings-card", { days: 7 }, empty)),
    ).toContain("No bookings in the next 7 days.");
    const failing = createHass();
    failing.callApi = async () => {
      throw new Error("boom");
    };
    expect(text(await mount("trek-bookings-card", {}, failing))).toContain(
      "Could not load bookings",
    );
    const noCalendar = createHass();
    const registry = (await noCalendar.callWS({
      type: "config/entity_registry/list",
    })) as {
      unique_id: string;
    }[];
    const filtered = registry.filter((e) => !e.unique_id.endsWith("_trips"));
    noCalendar.callWS = async <T>() => filtered as T;
    expect(text(await mount("trek-bookings-card", {}, noCalendar))).toContain(
      "no trips calendar",
    );
  });

  it("shows loading until the calendar answers and drops stale answers", async () => {
    const hass = createHass();
    let resolve: (value: unknown) => void = () => {};
    hass.callApi = <T>() =>
      new Promise<T>((r) => (resolve = r as (value: unknown) => void));
    const card = await mount("trek-bookings-card", {}, hass);
    expect(text(card)).toContain("Loading");
    const stale = resolve;
    void (card as unknown as { load(): Promise<void> }).load();
    stale([]);
    await settle(card);
    expect(text(card)).toContain("Loading");
    resolve([]);
    await settle(card);
    expect(text(card)).toContain("No bookings");
  });

  it("drops a stale failure", async () => {
    const hass = createHass();
    const rejects: ((reason: unknown) => void)[] = [];
    hass.callApi = <T>() =>
      new Promise<T>((_r, reject) => rejects.push(reject));
    const card = await mount("trek-bookings-card", {}, hass);
    void (card as unknown as { load(): Promise<void> }).load();
    rejects[0]!(new Error("old"));
    await settle(card);
    expect(text(card)).toContain("Loading");
  });

  it("keeps the last bookings with a warning when a refresh fails", async () => {
    const hass = createHass();
    const card = await mount("trek-bookings-card", {}, hass);
    expect(text(card)).toContain("Lisbon to Porto");
    expect(text(card)).not.toContain("Could not refresh");
    hass.callApi = async () => {
      throw new Error("boom");
    };
    await (card as unknown as { load(): Promise<void> }).load();
    await settle(card);
    expect(text(card)).toContain("Could not refresh bookings");
    expect(text(card)).toContain("Lisbon to Porto");

    const empty = createHass({ accounts: ["apikey"] });
    const quiet = await mount("trek-bookings-card", {}, empty);
    empty.callApi = async () => {
      throw new Error("boom");
    };
    await (quiet as unknown as { load(): Promise<void> }).load();
    await settle(quiet);
    expect(text(quiet)).toContain("Could not refresh bookings");
    expect(text(quiet)).toContain("No bookings");
  });

  it("validates days and max_items", () => {
    const card = document.createElement("trek-bookings-card") as HTMLElement & {
      setConfig(config: unknown): void;
    };
    expect(() => card.setConfig({ type: "x", days: 0 })).toThrow('"days"');
    expect(() => card.setConfig({ type: "x", max_items: 2.5 })).toThrow(
      '"max_items"',
    );
    expect(() => card.setConfig({ type: "x", days: "3" })).toThrow('"days"');
    const Card = customElements.get("trek-bookings-card") as unknown as {
      getStubConfig(): unknown;
    };
    expect(Card.getStubConfig()).toEqual({ type: "custom:trek-bookings-card" });
  });

  it("does not load without hass", async () => {
    const card = document.createElement("trek-bookings-card") as HTMLElement & {
      load(): Promise<void>;
    };
    await card.load();
  });
});

describe("trek-stats-card", () => {
  it("renders labelled tiles that open more-info", async () => {
    const card = await mount("trek-stats-card", {}, createHass());
    const tiles = [...card.shadowRoot!.querySelectorAll("button")];
    expect(
      tiles.map((t) => t.textContent!.replace(/\s+/g, " ").trim()),
    ).toEqual([
      "9 Countries",
      "31 Cities",
      "148 Places",
      "96 Days",
      "48,210 km Distance",
      "12 Trips",
      "7 Bucket list",
    ]);
    // Seven tiles balance as 4 + 3 instead of leaving one tile alone.
    expect(
      (
        card.shadowRoot!.querySelector(".tiles") as HTMLElement
      ).style.getPropertyValue("--trek-cols"),
    ).toBe("4");
    const events: CustomEvent[] = [];
    card.addEventListener("hass-more-info", (e) =>
      events.push(e as CustomEvent),
    );
    tiles[0]!.click();
    expect(events[0]!.detail).toEqual({
      entityId: "sensor.trek_admin_countries_visited",
    });
    const Card = customElements.get("trek-stats-card") as unknown as {
      getStubConfig(): unknown;
    };
    expect(Card.getStubConfig()).toEqual({ type: "custom:trek-stats-card" });
  });

  it("shows a dash for unknown values and a hint without statistics", async () => {
    const hass = createHass();
    hass.states["sensor.trek_admin_cities_visited"]!.state = "unknown";
    const card = await mount("trek-stats-card", {}, hass);
    expect(
      card
        .shadowRoot!.querySelectorAll("button")[1]!
        .textContent!.replace(/\s+/g, " ")
        .trim(),
    ).toBe("– Cities");
    const none = createHass();
    const registry = (await none.callWS({
      type: "config/entity_registry/list",
    })) as { unique_id: string }[];
    const filtered = registry.filter((e) =>
      /^[^_]+_(trip_status|trips)$/.test(e.unique_id),
    );
    none.callWS = async <T>() => filtered as T;
    expect(text(await mount("trek-stats-card", {}, none))).toContain(
      "No travel statistics",
    );
  });
});

describe("trek-packing-card", () => {
  it("shows packing and to-do progress with the open items", async () => {
    const hass = createHass();
    const card = await mount("trek-packing-card", { max_items: 1 }, hass);
    const content = text(card);
    expect(content).toContain("3 of 5 packed");
    expect(content).toContain("60%");
    expect(content).toContain("Power adapter");
    expect(content).not.toContain("Hiking shoes");
    expect(content).toContain("and 1 more");
    expect(content).toContain("1 of 3 done");
    expect(content).toContain("Book airport transfer");
    expect(content).toContain("Due Jul 8");
    expect(
      hass.calls.ws
        .filter((m) => m.type === "todo/item/list")
        .map((m) => m.entity_id),
    ).toEqual(["todo.trek_admin_packing", "todo.trek_admin_todos"]);
    const bars = card.shadowRoot!.querySelectorAll('[role="progressbar"]');
    expect(bars[0]!.getAttribute("aria-valuenow")).toBe("60");
    expect((card as unknown as { getCardSize(): number }).getCardSize()).toBe(
      5,
    );
  });

  it("shows a graceful OAuth hint for API-key accounts", async () => {
    const card = await mount(
      "trek-packing-card",
      {},
      createHass({ accounts: ["apikey"] }),
    );
    expect(text(card)).toContain("need TREK sign-in with OAuth");
    expect(card.shadowRoot!.querySelector('[role="progressbar"]')).toBeNull();
  });

  it("reports done lists and reloads when a list changes", async () => {
    const hass = createHass({ language: "nl" });
    const calls = () =>
      hass.calls.ws.filter((m) => m.type === "todo/item/list").length;
    hass.callWS = (async <T>(message: Record<string, unknown>) => {
      hass.calls.ws.push(message);
      if (message.type === "todo/item/list")
        return {
          items: [{ uid: "1", summary: "x", status: "completed" }],
        } as T;
      return createHass().callWS<T>(message);
    }) as typeof hass.callWS;
    const card = await mount("trek-packing-card", {}, hass);
    expect(text(card)).toContain("Alles is ingepakt.");
    expect(text(card)).toContain("Alle taken zijn klaar.");
    expect(calls()).toBe(2);
    card.hass = hass.withStates({
      "sensor.trek_admin_unread_notifications": "4",
    });
    await settle(card);
    expect(calls()).toBe(2);
    card.hass = hass.withStates({ "todo.trek_admin_todos": "0" });
    await settle(card);
    expect(calls()).toBe(4);
    vi.advanceTimersByTime(15 * 60_000);
    await settle(card);
    expect(calls()).toBe(6);
    card.remove();
  });

  it("falls back to sensor counts when the items cannot be read", async () => {
    const hass = createHass();
    const base = hass.callWS.bind(hass);
    hass.callWS = (async <T>(message: Record<string, unknown>) => {
      if (message.type === "todo/item/list") throw new Error("denied");
      return base<T>(message);
    }) as typeof hass.callWS;
    hass.states["sensor.trek_admin_packing_progress"]!.attributes = {};
    const card = await mount("trek-packing-card", {}, hass);
    const content = text(card);
    expect(content).toContain("2 open");
    expect(content).toContain("Could not load the list items.");
    expect(card.shadowRoot!.querySelector('[role="progressbar"]')).toBeNull();
  });

  it("skips lists without entities and drops stale answers", async () => {
    const hass = createHass();
    const registry = (await hass.callWS({
      type: "config/entity_registry/list",
    })) as { unique_id: string }[];
    const filtered = registry.filter(
      (e) => !/_(todos|open_todos)$/.test(e.unique_id),
    );
    const pending: ((value: unknown) => void)[] = [];
    hass.callWS = (<T>(message: Record<string, unknown>) => {
      if (message.type === "todo/item/list")
        return new Promise<T>((r) => pending.push(r as (v: unknown) => void));
      return Promise.resolve(filtered as T);
    }) as typeof hass.callWS;
    const card = await mount("trek-packing-card", {}, hass);
    expect(text(card)).not.toContain("To-dos");
    void (card as unknown as { load(): Promise<void> }).load();
    pending[0]!({ items: [] });
    await settle(card);
    expect(text(card)).not.toContain("Everything is packed");
    const loader = document.createElement(
      "trek-packing-card",
    ) as HTMLElement & { load(): Promise<void> };
    await loader.load();
    const Card = customElements.get("trek-packing-card") as unknown as {
      getStubConfig(): unknown;
    };
    expect(Card.getStubConfig()).toEqual({ type: "custom:trek-packing-card" });
    expect(() =>
      (loader as unknown as { setConfig(c: unknown): void }).setConfig({
        type: "x",
        max_items: 99,
      }),
    ).toThrow();
  });

  it("hides a list without entity or counts", async () => {
    const hass = createHass();
    const registry = (await hass.callWS({
      type: "config/entity_registry/list",
    })) as { unique_id: string }[];
    const filtered = registry.filter(
      (e) => !/_(packing|packing_progress)$/.test(e.unique_id),
    );
    hass.callWS = (async <T>(message: Record<string, unknown>) => {
      if (message.type === "todo/item/list") return { items: [] } as T;
      return filtered as T;
    }) as typeof hass.callWS;
    const card = await mount("trek-packing-card", {}, hass);
    expect(text(card)).not.toContain("packed");
    expect(text(card)).toContain("To-dos");
  });
});
