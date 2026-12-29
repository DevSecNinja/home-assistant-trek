import { afterEach, describe, expect, it, vi } from "vitest";
import { loadHaMap } from "../../src/cards/map";
import { createHass } from "../fixtures/hass";
import { mount, text } from "./helpers";

// Home Assistant defines `ha-map` only once its own map card loads; nothing
// in this file defines it up front.
afterEach(() => {
  delete window.loadCardHelpers;
  document.body.innerHTML = "";
  vi.useRealTimers();
});

describe("loading ha-map", () => {
  it("gives up when Home Assistant does not load it", async () => {
    expect(await loadHaMap(10)).toBe(false);
    window.loadCardHelpers = () => Promise.reject(new Error("no helpers"));
    expect(await loadHaMap(10)).toBe(false);
  });

  it("tells the card when the map is unavailable", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    const pending = mount("trek-map-card", {}, createHass());
    await vi.advanceTimersByTimeAsync(15_000);
    const card = await pending;
    vi.useRealTimers();
    await new Promise((resolve) => setTimeout(resolve, 0));
    await (card as unknown as { updateComplete: Promise<boolean> })
      .updateComplete;
    expect(text(card)).toContain("The Home Assistant map could not be loaded");
  });

  it("loads it through Home Assistant's map card", async () => {
    const createCardElement = vi.fn(() => {
      customElements.define("ha-map", class extends HTMLElement {});
      return document.createElement("div");
    });
    window.loadCardHelpers = async () => ({ createCardElement });
    const first = loadHaMap(1000);
    expect(loadHaMap(1000)).toBe(first);
    expect(await first).toBe(true);
    expect(createCardElement).toHaveBeenCalledTimes(1);
    expect(createCardElement).toHaveBeenCalledWith({
      type: "map",
      entities: ["zone.home"],
    });
    expect(await loadHaMap()).toBe(true);
  });
});
