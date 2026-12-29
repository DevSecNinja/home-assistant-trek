import { describe, expect, it } from "vitest";
import { ELEMENTS, register, versionFromUrl } from "../../src/index";

describe("registration", () => {
  it("defines every element and adds the cards and strategy to the pickers once", () => {
    for (const [name] of ELEMENTS)
      expect(customElements.get(name)).toBeDefined();
    register();
    expect(window.customCards!.map((c) => c.type)).toEqual([
      "trek-trip-card",
      "trek-bookings-card",
      "trek-stats-card",
      "trek-packing-card",
      "trek-map-card",
    ]);
    expect(
      window.customCards!.every((c) => c.preview && c.documentationURL),
    ).toBe(true);
    expect(window.customStrategies).toEqual([
      expect.objectContaining({
        type: "trek",
        strategyType: "dashboard",
        name: "TREK",
      }),
    ]);
  });

  it("registers on a fresh window object", () => {
    const target = {} as Window;
    register(target);
    expect(target.customCards).toHaveLength(5);
    expect(target.customStrategies).toHaveLength(1);
  });

  it("reads the version from the query Home Assistant loads the bundle with", () => {
    const base = "http://ha.local/trek_static/trek-cards.js";
    expect(versionFromUrl(`${base}?v=0.4.0-0123456789ab`)).toBe("0.4.0");
    expect(versionFromUrl(`${base}?v=1.0.0-beta.1-abcdef012345`)).toBe(
      "1.0.0-beta.1",
    );
    expect(versionFromUrl(`${base}?v=dev`)).toBe("dev");
    expect(versionFromUrl(base)).toBe("unknown");
  });
});
