import { describe, expect, it } from "vitest";
import {
  dayKey,
  formatClock,
  formatDate,
  formatDateRange,
  formatDay,
  formatMoney,
  formatNumber,
  formatRelative,
  formatTime,
  isThisYear,
  localKey,
  parseDate,
  timeZone,
} from "../../src/format";
import { strings } from "../../src/localize";

const hass = {
  locale: { language: "en-GB", time_format: "24", time_zone: "server" },
  config: { time_zone: "Europe/Amsterdam" },
};

describe("format", () => {
  it("keeps date-only values on their calendar day in any time zone", () => {
    const tokyo = { ...hass, config: { time_zone: "Pacific/Honolulu" } };
    expect(formatDate(tokyo, "2026-07-01")).toBe("1 Jul 2026");
    expect(formatDate(hass, "2026-07-01", false)).toBe("1 Jul");
    expect(formatDateRange(hass, "2026-07-01", "2026-07-14")).toMatch(
      /^1\s?–\s?14 Jul 2026$/,
    );
    expect(formatDateRange(hass, "2026-07-01", undefined)).toBe("1 Jul 2026");
    expect(dayKey(hass, "2026-07-01")).toBe("2026-07-01");
    expect(formatDay(hass, "2026-07-06")).toBe("Mon 6 Jul");
  });

  it("knows whether a value is in the current year", () => {
    const now = new Date("2026-12-31T23:30:00+00:00");
    // 00:30 on 1 January in Amsterdam, so already next year there.
    expect(isThisYear(hass, "2027-01-01", now)).toBe(true);
    expect(isThisYear(hass, "2026-12-31", now)).toBe(false);
    expect(isThisYear(hass, "", now)).toBe(false);
  });

  it("formats timestamps in the Home Assistant time zone", () => {
    expect(formatTime(hass, "2026-07-06T07:15:00+00:00")).toBe("09:15");
    expect(formatTime(hass, "2026-07-06")).toBe("");
    expect(dayKey(hass, "2026-07-05T23:30:00+00:00")).toBe("2026-07-06");
    const twelve = { ...hass, locale: { ...hass.locale, time_format: "12" } };
    expect(formatTime(twelve, "2026-07-06T07:15:00+00:00")).toMatch(
      /9:15\sam/i,
    );
    const auto = {
      ...hass,
      locale: { ...hass.locale, time_format: "language" },
    };
    expect(formatTime(auto, "2026-07-06T07:15:00+00:00")).toBe("09:15");
  });

  it("uses the browser time zone when the profile asks for it", () => {
    const local = { ...hass, locale: { ...hass.locale, time_zone: "local" } };
    expect(timeZone(local)).toBe(
      Intl.DateTimeFormat().resolvedOptions().timeZone,
    );
    expect(timeZone({ config: { time_zone: "" } })).toBe("UTC");
  });

  it("formats wall-clock times without a time zone", () => {
    expect(formatClock(hass, "09:05")).toBe("09:05");
    expect(formatClock(hass, "9:05:30")).toBe("09:05");
    const twelve = { ...hass, locale: { ...hass.locale, time_format: "12" } };
    expect(formatClock(twelve, "21:30")).toMatch(/^9:30\spm$/i);
    expect(formatClock(hass, "24:00")).toBe("");
    expect(formatClock(hass, "12:60")).toBe("");
    expect(formatClock(hass, null)).toBe("");
  });

  it("ignores invalid values", () => {
    expect(parseDate("not a date")).toBeNull();
    expect(parseDate(42)).toBeNull();
    expect(formatDate(hass, "")).toBe("");
    expect(formatDay(hass, undefined)).toBe("");
    expect(dayKey(hass, null)).toBe("");
    expect(formatRelative(hass, "nope", new Date())).toBe("");
    expect(formatDateRange(hass, undefined, undefined)).toBe("");
  });

  it("formats relative times and money", () => {
    const now = new Date("2026-07-05T08:00:00Z");
    expect(formatRelative(hass, "2026-07-06T08:00:00Z", now)).toBe("tomorrow");
    expect(formatRelative(hass, "2026-07-05T11:00:00Z", now)).toBe(
      "in 3 hours",
    );
    expect(formatRelative(hass, "2026-07-05T07:30:00Z", now)).toBe(
      "30 minutes ago",
    );
    expect(formatRelative(hass, "2026-07-05T08:00:20Z", now)).toBe(
      "this minute",
    );
    expect(formatMoney(hass, 2450, "EUR")).toBe("€2,450");
    expect(formatMoney(hass, 2450, "points")).toBe("2,450 points");
    expect(formatMoney(hass, 2450, undefined)).toBe("2,450");
    expect(formatDate({ config: { time_zone: "UTC" } }, "2026-07-01")).toBe(
      "Jul 1, 2026",
    );
  });
});

describe("number format", () => {
  const withFormat = (number_format: string) => ({
    ...hass,
    locale: { ...hass.locale, language: "en", number_format },
  });

  it("follows the number format of the user profile", () => {
    expect(formatNumber(withFormat("language"), 48210)).toBe("48,210");
    expect(formatNumber(withFormat("comma_decimal"), 48210.5)).toBe("48,210.5");
    expect(formatNumber(withFormat("decimal_comma"), 48210.5)).toBe("48.210,5");
    expect(formatNumber(withFormat("space_comma"), 48210.5)).toMatch(
      /^48\s210,5$/,
    );
    expect(formatNumber(withFormat("quote_decimal"), 48210.5)).toMatch(
      /^48.210\.5$/,
    );
    expect(formatNumber(withFormat("none"), 48210.5)).toBe("48210.5");
    expect(formatNumber(withFormat("system"), 48210)).toBe(
      new Intl.NumberFormat().format(48210),
    );
  });

  it("applies the preference to money too", () => {
    expect(formatMoney(withFormat("decimal_comma"), 2450, "points")).toBe(
      "2.450 points",
    );
    expect(formatMoney(withFormat("none"), 2450, undefined)).toBe("2450");
  });
});

describe("localKey", () => {
  it("orders date-only and timed values by wall-clock time in the display zone", () => {
    const honolulu = { ...hass, config: { time_zone: "Pacific/Honolulu" } };
    // 23:00 on 6 July in Honolulu is already 7 July in UTC.
    expect(localKey(honolulu, "2026-07-07T09:00:00Z")).toBe(
      "2026-07-06T23:00:00",
    );
    expect(localKey(honolulu, "2026-07-07")).toBe("2026-07-07");
    expect(localKey(honolulu, "nope")).toBe("");
  });
});

describe("localize", () => {
  it("counts the days since the last trip", () => {
    const en = strings({ language: "en" });
    const nl = strings({ language: "nl" });
    expect(en.sinceLastTrip(1, "Rome")).toBe("1 day since Rome");
    expect(en.sinceLastTrip(40, "Rome")).toBe("40 days since Rome");
    expect(nl.sinceLastTrip(1, "Rome")).toBe("1 dag sinds Rome");
    expect(nl.sinceLastTrip(40, "Rome")).toBe("40 dagen sinds Rome");
  });

  it("picks Dutch for nl locales and English otherwise", () => {
    expect(strings({ locale: { language: "nl" } }).statsTitle).toBe(
      "Reisstatistieken",
    );
    expect(strings({ language: "nl-BE" }).noTrip).toBe("Geen reizen gepland");
    expect(strings({ language: "de" }).statsTitle).toBe("Travel statistics");
    expect(strings().today).toMatch(/Today|Vandaag/);
    expect(strings({ locale: {} }).today).toMatch(/Today|Vandaag/);
    const original = navigator.language;
    Object.defineProperty(navigator, "language", {
      value: "",
      configurable: true,
    });
    expect(strings().today).toBe("Today");
    Object.defineProperty(navigator, "language", {
      value: original,
      configurable: true,
    });
  });

  it("has the same keys in every language", () => {
    const en = strings({ language: "en" });
    const nl = strings({ language: "nl" });
    expect(Object.keys(nl).sort()).toEqual(Object.keys(en).sort());
    expect(Object.keys(nl.types).sort()).toEqual(Object.keys(en.types).sort());
    expect(en.openCount(1)).toBe("1 open");
    expect(en.openCount(3)).toBe("3 open");
    for (const s of [en, nl]) {
      expect(s.inDays(3)).toContain("3");
      expect(s.dayOf(2, 9)).toContain("9");
      expect(s.noBookings(14)).toContain("14");
      expect(s.packedOf(1, 2)).toContain("2");
      expect(s.doneOf(1, 2)).toContain("2");
      expect(s.more(4)).toContain("4");
      expect(s.openCount(5)).toContain("5");
    }
  });
});
