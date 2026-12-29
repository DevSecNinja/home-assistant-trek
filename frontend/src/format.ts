import type { HomeAssistant } from "./types";

type Hass = Pick<HomeAssistant, "language" | "locale" | "config">;

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;

export function locale(hass: Hass): string {
  return hass.locale?.language || hass.language || "en";
}

/** Home Assistant's user profile chooses browser ("local") or server time. */
export function timeZone(hass: Hass): string {
  if (hass.locale?.time_zone === "local") {
    return Intl.DateTimeFormat().resolvedOptions().timeZone;
  }
  return hass.config.time_zone || "UTC";
}

/** Home Assistant's time format: "12", "24", or follow the language. */
function hour12(hass: Hass): boolean {
  const format = hass.locale?.time_format;
  if (format === "12") return true;
  if (format === "24") return false;
  const cycle = new Intl.DateTimeFormat(locale(hass), {
    hour: "numeric",
  }).resolvedOptions().hourCycle;
  return cycle === "h11" || cycle === "h12";
}

/**
 * Parse an ISO date or timestamp. Date-only values become midnight UTC and are
 * formatted in UTC, so a trip from 2026-07-01 never shows as 30 June.
 */
export function parseDate(
  value: unknown,
): { date: Date; allDay: boolean } | null {
  if (typeof value !== "string" || !value) return null;
  const allDay = DATE_ONLY.test(value);
  const date = new Date(allDay ? `${value}T00:00:00Z` : value);
  return Number.isNaN(date.getTime()) ? null : { date, allDay };
}

function zone(hass: Hass, allDay: boolean): string {
  return allDay ? "UTC" : timeZone(hass);
}

/** "1 Jul 2026" style date. */
export function formatDate(
  hass: Hass,
  value: unknown,
  withYear = true,
): string {
  const parsed = parseDate(value);
  if (!parsed) return "";
  return new Intl.DateTimeFormat(locale(hass), {
    day: "numeric",
    month: "short",
    year: withYear ? "numeric" : undefined,
    timeZone: zone(hass, parsed.allDay),
  }).format(parsed.date);
}

/** "1 – 14 Jul 2026" for a trip. */
export function formatDateRange(
  hass: Hass,
  start: unknown,
  end: unknown,
): string {
  const from = parseDate(start);
  const to = parseDate(end);
  if (!from || !to) return formatDate(hass, start) || formatDate(hass, end);
  const format = new Intl.DateTimeFormat(locale(hass), {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: zone(hass, from.allDay && to.allDay),
  });
  return format.formatRange(from.date, to.date);
}

export function formatTime(hass: Hass, value: unknown): string {
  const parsed = parseDate(value);
  if (!parsed || parsed.allDay) return "";
  const twelve = hour12(hass);
  return new Intl.DateTimeFormat(locale(hass), {
    hour: twelve ? "numeric" : "2-digit",
    minute: "2-digit",
    hour12: twelve,
    timeZone: timeZone(hass),
  }).format(parsed.date);
}

/** A wall-clock time such as "09:00" in the user's 12 or 24 hour format. */
export function formatClock(hass: Hass, value: unknown): string {
  const match =
    typeof value === "string" ? /^(\d{1,2}):(\d{2})/.exec(value) : null;
  if (!match || Number(match[1]) > 23 || Number(match[2]) > 59) return "";
  const twelve = hour12(hass);
  return new Intl.DateTimeFormat(locale(hass), {
    hour: twelve ? "numeric" : "2-digit",
    minute: "2-digit",
    hour12: twelve,
    timeZone: "UTC",
  }).format(Date.UTC(1970, 0, 1, Number(match[1]), Number(match[2])));
}

/** Weekday and date for a timeline group heading: "Wed 1 Jul". */
export function formatDay(hass: Hass, value: unknown): string {
  const parsed = parseDate(value);
  if (!parsed) return "";
  return new Intl.DateTimeFormat(locale(hass), {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: zone(hass, parsed.allDay),
  }).format(parsed.date);
}

/** Calendar day key (YYYY-MM-DD) of a value in the display time zone. */
export function dayKey(hass: Hass, value: unknown): string {
  const parsed = parseDate(value);
  if (!parsed) return "";
  if (parsed.allDay) return (value as string).slice(0, 10);
  const parts = new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    timeZone: timeZone(hass),
  }).format(parsed.date);
  return parts;
}

/** Whether a value falls in the same calendar year as `now`. */
export function isThisYear(hass: Hass, value: unknown, now: Date): boolean {
  const key = dayKey(hass, value);
  return (
    key !== "" &&
    key.slice(0, 4) === dayKey(hass, now.toISOString()).slice(0, 4)
  );
}

/** "in 3 hours", "tomorrow", "2 days ago". */
export function formatRelative(hass: Hass, value: unknown, now: Date): string {
  const parsed = parseDate(value);
  if (!parsed) return "";
  const seconds = (parsed.date.getTime() - now.getTime()) / 1000;
  const format = new Intl.RelativeTimeFormat(locale(hass), { numeric: "auto" });
  const units: [Intl.RelativeTimeFormatUnit, number][] = [
    ["day", 86_400],
    ["hour", 3_600],
    ["minute", 60],
  ];
  for (const [unit, size] of units) {
    if (Math.abs(seconds) >= size) {
      return format.format(Math.round(seconds / size), unit);
    }
  }
  return format.format(0, "minute");
}

/** Sortable wall-clock key in the display time zone: `YYYY-MM-DD` for a
 * date-only value, `YYYY-MM-DDTHH:mm:ss` for a timestamp. A day's date-only
 * key sorts before its timestamps. */
export function localKey(hass: Hass, value: unknown): string {
  const parsed = parseDate(value);
  if (!parsed) return "";
  if (parsed.allDay) return (value as string).slice(0, 10);
  const parts: Record<string, string> = {};
  for (const part of new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
    timeZone: timeZone(hass),
  }).formatToParts(parsed.date)) {
    parts[part.type] = part.value;
  }
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}:${parts.second}`;
}

/**
 * Locales for Home Assistant's number format preference, as its own frontend
 * maps them; `undefined` follows the browser.
 */
function numberLocale(hass: Hass): string | string[] | undefined {
  switch (hass.locale?.number_format) {
    case "comma_decimal":
      return ["en-US", "en"];
    case "decimal_comma":
      return ["de", "es", "it"];
    case "space_comma":
      return ["fr", "sv", "cs"];
    case "quote_decimal":
      return ["de-CH"];
    case "none":
      return "en-US";
    case "system":
      return undefined;
    default:
      return locale(hass);
  }
}

export function formatNumber(
  hass: Hass,
  value: number,
  options: Intl.NumberFormatOptions = {},
): string {
  const grouping =
    hass.locale?.number_format === "none" ? { useGrouping: false } : {};
  return new Intl.NumberFormat(numberLocale(hass), {
    ...options,
    ...grouping,
  }).format(value);
}

/** Budget amounts with an ISO currency code, or a plain number otherwise. */
export function formatMoney(
  hass: Hass,
  value: number,
  currency: unknown,
): string {
  if (typeof currency === "string" && /^[A-Z]{3}$/.test(currency)) {
    return formatNumber(hass, value, {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
    });
  }
  const amount = formatNumber(hass, value, { maximumFractionDigits: 0 });
  return typeof currency === "string" && currency
    ? `${amount} ${currency}`
    : amount;
}
