import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type {
  HaMapElement,
  MapLocation,
  MapPath,
  TrekMapCard,
} from "../../src/cards/map";
import { APIKEY, createHass, OAUTH, TRIP_MAP } from "../fixtures/hass";
import { mount, settle, text } from "./helpers";

// Home Assistant's own map, reduced to the properties the card sets.
class FakeHaMap extends HTMLElement {
  entities?: string[];
  paths?: MapPath[];
  editableLocations?: MapLocation[];
  themeMode?: string;
  fitBounds = vi.fn();
}
customElements.define("ha-map", FakeHaMap);

type Card = TrekMapCard & HTMLElement;

function haMap(card: HTMLElement): FakeHaMap & HaMapElement {
  return card.shadowRoot!.querySelector("ha-map") as FakeHaMap;
}

async function click(card: HTMLElement, id: string) {
  haMap(card).dispatchEvent(
    new CustomEvent("editable-location-clicked", { detail: { id } }),
  );
  await settle(card);
  return card.shadowRoot!.querySelector<HTMLElement>(".popup");
}

function popupText(card: HTMLElement): string {
  return (card.shadowRoot!.querySelector(".popup")?.textContent ?? "")
    .replace(/\s+/g, " ")
    .trim();
}

beforeEach(() => {
  vi.useFakeTimers({
    shouldAdvanceTime: true,
    toFake: ["Date", "setInterval", "clearInterval"],
  });
  vi.setSystemTime(new Date("2026-07-02T10:00:00+02:00"));
});

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

describe("trek-map-card", () => {
  it("subscribes to the trip map of its account and draws the trip", async () => {
    const hass = createHass();
    const card = await mount<Card>("trek-map-card", {}, hass);
    expect(hass.subscriptions.map((s) => s.message)).toEqual([
      { type: "trek/trip_map/subscribe", entry_id: OAUTH.entry },
    ]);
    const content = text(card);
    expect(content).toContain("Trip map");
    expect(content).toContain("Current trip");
    expect(content).toContain("Summer in Portugal");
    expect(content).toContain("Day 2 of 3");
    expect(content).toContain("Day 1");
    expect(content).toContain("Day 2 (Today)");
    expect(content).not.toContain("OAuth");

    const map = haMap(card);
    expect(map.themeMode).toBe("auto");
    expect(map.entities).toBeUndefined();
    // Ideas are hidden by default; transport is shown.
    expect(map.editableLocations!.map((l) => l.id)).toEqual([
      "transport-0-0",
      "transport-0-1",
      "stay-0",
      "place-1-0",
      "place-1-1",
      "place-2-0",
      "place-2-1",
    ]);
    const today = map.editableLocations!.at(-1)!;
    expect(today).toMatchObject({
      location: [38.6975, -9.2032],
      elementSize: [30, 30],
      title: "Day 2, 2. Pastéis de Belém",
      activatable: true,
      fit: true,
    });
    expect(today.element.textContent).toBe("2");
    expect(today.element.style.opacity).toBe("1");
    const faded = map.editableLocations!.find((l) => l.id === "place-1-0")!;
    expect(faded.element.style.opacity).toBe("0.5");
    expect(faded.elementSize).toEqual([24, 24]);
    const stay = map.editableLocations!.find((l) => l.id === "stay-0")!;
    expect(stay.title).toBe("Stay: Casa do Rio");
    expect(stay.element.querySelector("ha-icon")).toMatchObject({
      icon: "mdi:bed",
    });
    const airport = map.editableLocations![0]!;
    expect(airport).toMatchObject({
      title: "Amsterdam to Lisbon: Amsterdam Schiphol (AMS)",
      fit: false,
    });

    expect(map.paths!.map((p) => [p.name, p.color, p.points.length])).toEqual([
      ["Amsterdam to Lisbon", "#546e7a", 2],
      ["Day 1: Arrival", "rgba(229, 57, 53, 0.35)", 2],
      ["Day 2", "#1e88e5", 2],
    ]);
    const [flight, arrival, belem] = map.paths!;
    expect(flight!.points[1]!.timestamp.toISOString()).toBe(
      "2026-07-01T08:30:00.000Z",
    );
    expect(arrival!.points[0]!.point).toEqual([38.7075, -9.1365]);
    // A place without a time sits at noon of its day.
    expect(arrival!.points[1]!.timestamp.getTime()).toBe(
      new Date("2026-07-01T12:00").getTime(),
    );
    expect(belem!.points[0]!.timestamp.getTime()).toBe(
      new Date("2026-07-02T09:00").getTime(),
    );

    expect(map.fitBounds).toHaveBeenCalledTimes(1);
    expect(map.fitBounds.mock.calls[0]![0]).toHaveLength(5);
    expect(map.fitBounds.mock.calls[0]![1]).toEqual({ zoom: 15, pad: 0.1 });
    // A new event with the same trip keeps the view.
    hass.subscriptions[0]!.callback(structuredClone(TRIP_MAP[OAUTH.entry]));
    await settle(card);
    expect(map.fitBounds).toHaveBeenCalledTimes(1);
    expect(card.getCardSize()).toBe(8);
  });

  it("follows its options for ideas, transport, people and the theme", async () => {
    const card = await mount<Card>(
      "trek-map-card",
      {
        show_ideas: true,
        show_transport: false,
        theme_mode: "dark",
        entities: ["person.alex"],
      },
      createHass(),
    );
    const map = haMap(card);
    expect(map.themeMode).toBe("dark");
    expect(map.entities).toEqual(["person.alex"]);
    const ids = map.editableLocations!.map((l) => l.id);
    expect(ids[0]).toBe("idea-0");
    expect(ids.some((id) => id.startsWith("transport"))).toBe(false);
    expect(map.paths!.map((p) => p.name)).toEqual(["Day 1: Arrival", "Day 2"]);
    expect(map.editableLocations![0]!.title).toBe("Idea: Sintra");
  });

  it("opens a popup with details and a link to the trip", async () => {
    const card = await mount<Card>(
      "trek-map-card",
      { show_ideas: true },
      createHass(),
    );
    expect(card.shadowRoot!.querySelector(".popup")).toBeNull();

    const popup = await click(card, "place-2-0");
    expect(popup!.getAttribute("aria-label")).toBe("Torre de Belém");
    expect(popupText(card)).toContain("Torre de Belém");
    expect(popupText(card)).toContain("Day 2 · Thu, Jul 2 · 09:00 – 10:30");
    expect(popupText(card)).toContain("Sight");
    expect(popupText(card)).toContain("Av. Brasília, Lisboa");
    const link = popup!.querySelector("a")!;
    expect(link.textContent).toContain("Open in TREK");
    expect(link.getAttribute("href")).toBe("https://trek.example.com/trips/7");
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");

    await click(card, "place-1-1");
    expect(popupText(card)).toContain("Time Out Market");
    expect(popupText(card)).toContain("Day 1 · Wed, Jul 1");
    expect(popupText(card)).not.toContain("·  ·");

    await click(card, "stay-0");
    expect(popupText(card)).toContain("Casa do Rio");
    expect(popupText(card)).toContain("Stay · Jul 1 – 14");
    expect(popupText(card)).toContain("Check-in 15:00 · Check-out 11:00");
    expect(popupText(card)).toContain("Rua do Rio 10, Lisboa");

    await click(card, "idea-0");
    expect(
      [...card.shadowRoot!.querySelectorAll(".popup span")].map(
        (e) => e.textContent,
      ),
    ).toEqual(["Idea", "Day trip"]);

    await click(card, "transport-0-1");
    expect(popupText(card)).toContain("Lisbon Humberto Delgado (LIS)");
    expect(popupText(card)).toContain("Flight: Amsterdam to Lisbon");
    expect(popupText(card)).toContain("Jul 1 07:30 – Jul 1 10:30");

    // Escape and the close button close it; other keys do not.
    const mapBox = card.shadowRoot!.querySelector(".map")!;
    mapBox.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
    await settle(card);
    expect(card.shadowRoot!.querySelector(".popup")).not.toBeNull();
    mapBox.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    await settle(card);
    expect(card.shadowRoot!.querySelector(".popup")).toBeNull();
    mapBox.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));

    await click(card, "idea-0");
    card.shadowRoot!.querySelector<HTMLButtonElement>(".popup .close")!.click();
    await settle(card);
    expect(card.shadowRoot!.querySelector(".popup")).toBeNull();

    // An unknown marker opens nothing.
    expect(await click(card, "nothing")).toBeNull();
  });

  it("describes transport without times and hides unsafe links", async () => {
    const hass = createHass();
    const card = await mount<Card>("trek-map-card", {}, hass);
    const event = structuredClone(TRIP_MAP[OAUTH.entry]!);
    event.trip = { ...(event.trip as object), url: "javascript:alert(1)" };
    event.transport = [
      {
        title: "Night boat",
        type: "submarine",
        start: null,
        end: null,
        points: [
          { name: "A", lat: 1, lng: 1 },
          { name: "B", lat: 2, lng: 2 },
        ],
      },
    ];
    event.stays = [
      { name: "Hut", lat: 3, lng: 3, start_date: null, end_date: null },
    ];
    hass.subscriptions[0]!.callback(event);
    await settle(card);
    await click(card, "transport-0-0");
    expect(popupText(card)).toContain("Booking: Night boat");
    expect(card.shadowRoot!.querySelector(".popup a")).toBeNull();
    await click(card, "stay-0");
    expect(popupText(card)).toBe("Hut Stay");
  });

  it("shows the next trip with dates and an OAuth hint for transport", async () => {
    const hass = createHass({ accounts: ["apikey"] });
    const card = await mount<Card>("trek-map-card", {}, hass);
    expect(hass.subscriptions[0]!.message.entry_id).toBe(APIKEY.entry);
    const content = text(card);
    expect(content).toContain("Next trip");
    expect(content).toContain("City break Vienna");
    expect(content).toContain("Jul 20 – 23");
    expect(content).toContain("Day 1");
    expect(content).toContain(
      "Flights and trains need TREK sign-in with OAuth",
    );
    expect(card.shadowRoot!.querySelector(".legend li")!.className).toBe("");
    const hidden = await mount<Card>(
      "trek-map-card",
      { show_transport: false },
      hass,
    );
    expect(text(hidden)).not.toContain("OAuth");
  });

  it("shows hints without a trip, without places and when it fails", async () => {
    const hass = createHass();
    const card = await mount<Card>("trek-map-card", {}, hass);
    const subscription = hass.subscriptions[0]!;
    subscription.callback({ status: "none", trip: null });
    await settle(card);
    expect(text(card)).toContain(
      "No current or upcoming trip to show on the map",
    );

    subscription.callback({
      status: "upcoming",
      trip: { id: 9, title: "Somewhere", start_date: null, end_date: null },
      today: null,
      days: [{ day_number: 1, places: [] }],
    });
    await settle(card);
    expect(text(card)).toContain("Somewhere");
    expect(text(card)).toContain("no places with a location yet");
    expect(haMap(card)).toBeNull();

    subscription.callback({
      status: "current",
      trip: { id: 9, title: "Somewhere" },
      today: 2,
      days: [],
      ideas: [{ name: "Idea", lat: 1, lng: 1 }],
    });
    await settle(card);
    expect(text(card)).toContain("Day 2 of 2");
    expect(text(card)).toContain("no places with a location yet");

    hass.connection!.subscribeMessage = () =>
      Promise.reject(new Error("unknown command"));
    const failing = await mount<Card>("trek-map-card", {}, hass);
    expect(text(failing)).toContain("Could not load the trip map");
  });

  it("unsubscribes when removed and follows a change of account", async () => {
    const hass = createHass({ accounts: ["oauth", "apikey"] });
    const card = await mount<Card>(
      "trek-map-card",
      { device: OAUTH.device },
      hass,
    );
    const [first] = hass.subscriptions;
    expect(first!.active).toBe(true);

    // New hass objects for the same entry keep the subscription.
    card.hass = hass.withStates({});
    await settle(card);
    expect(hass.subscriptions).toHaveLength(1);

    card.remove();
    await settle(card);
    expect(first!.active).toBe(false);
    // Late events of a closed subscription are ignored.
    first!.callback({ status: "none" });

    document.body.append(card);
    await settle(card);
    expect(hass.subscriptions).toHaveLength(2);
    expect(text(card)).toContain("Summer in Portugal");

    card.setConfig({ type: "custom:trek-map-card", device: APIKEY.device });
    await settle(card);
    expect(hass.subscriptions[1]!.active).toBe(false);
    expect(hass.subscriptions[2]!.message.entry_id).toBe(APIKEY.entry);
    expect(text(card)).toContain("City break Vienna");
    expect(text(card)).not.toContain("Summer in Portugal");

    // Without an account or a connection there is nothing to follow.
    card.setConfig({ type: "custom:trek-map-card", device: "dev-gone" });
    await settle(card);
    expect(hass.subscriptions[2]!.active).toBe(false);
    expect(hass.subscriptions).toHaveLength(3);
    const offline = await mount<Card>(
      "trek-map-card",
      {},
      {
        ...createHass(),
        connection: undefined,
      },
    );
    expect(text(offline)).toContain("Loading");
  });

  it("drops a failure of a subscription it already left", async () => {
    const hass = createHass({ accounts: ["oauth", "apikey"] });
    let reject: (error: unknown) => void = () => undefined;
    const subscribe = hass.connection!.subscribeMessage;
    hass.connection!.subscribeMessage = () =>
      new Promise((_, fail) => {
        reject = fail;
      });
    const card = await mount<Card>(
      "trek-map-card",
      { device: OAUTH.device },
      hass,
    );
    hass.connection!.subscribeMessage = subscribe;
    card.setConfig({ type: "custom:trek-map-card", device: APIKEY.device });
    await settle(card);
    reject(new Error("late"));
    await settle(card);
    expect(text(card)).toContain("City break Vienna");
    expect(text(card)).not.toContain("could not be loaded");
  });

  it("speaks Dutch", async () => {
    const card = await mount<Card>(
      "trek-map-card",
      {},
      createHass({ language: "nl" }),
    );
    const content = text(card);
    expect(content).toContain("Reiskaart");
    expect(content).toContain("Dag 2 (Vandaag)");
    await click(card, "place-2-0");
    expect(popupText(card)).toContain("Openen in TREK");
  });

  it("validates its configuration", async () => {
    const card = document.createElement("trek-map-card") as Card;
    const set = (config: Record<string, unknown>) => () =>
      card.setConfig({ type: "custom:trek-map-card", ...config });
    expect(set({ show_ideas: "yes" })).toThrow('"show_ideas"');
    expect(set({ show_transport: 1 })).toThrow('"show_transport"');
    expect(set({ theme_mode: "sepia" })).toThrow('"theme_mode"');
    expect(set({ entities: "person.alex" })).toThrow('"entities"');
    expect(set({ entities: [1] })).toThrow('"entities"');
    expect(
      set({
        show_ideas: true,
        show_transport: false,
        theme_mode: "light",
        entities: ["person.alex"],
      }),
    ).not.toThrow();
    const ctor = customElements.get("trek-map-card") as unknown as {
      getStubConfig(): Record<string, unknown>;
    };
    expect(ctor.getStubConfig()).toMatchObject({
      type: "custom:trek-map-card",
    });
  });
});
