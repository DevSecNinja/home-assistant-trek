import { describe, expect, it } from "vitest";
import { ELEMENTS, register, VERSION } from "../../src/index";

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
    expect(VERSION).toBe("test");
  });

  it("registers on a fresh window object", () => {
    const target = {} as Window;
    register(target);
    expect(target.customCards).toHaveLength(4);
    expect(target.customStrategies).toHaveLength(1);
  });
});
