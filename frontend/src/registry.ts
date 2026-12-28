import type { HomeAssistant } from "./types";

/** Entity keys of contracts/ha-entities.md: the suffix of `<entry_id>_<key>`. */
export const ENTITY_KEYS = [
  "trip_status",
  "travelling",
  "current_trip",
  "current_trip_day",
  "next_trip",
  "days_until_next_trip",
  "trip_departure",
  "trip_return",
  "next_reservation",
  "next_reservation_start",
  "total_trips",
  "countries_visited",
  "cities_visited",
  "places_visited",
  "days_travelled",
  "distance_travelled",
  "bucket_list",
  "trip_budget",
  "packing_progress",
  "open_todos",
  "unread_notifications",
  "trips",
  "packing",
  "todos",
] as const;

export type EntityKey = (typeof ENTITY_KEYS)[number];

const KNOWN = new Set<string>(ENTITY_KEYS);

/** One TREK config entry and its device, with entity IDs by key. */
export interface TrekAccount {
  entryId: string;
  deviceId: string | null;
  name: string;
  entities: Partial<Record<EntityKey, string>>;
}

export interface AccountTarget {
  device?: string;
  entry?: string;
}

export type Selection =
  | { account: TrekAccount; error?: undefined }
  | { account?: undefined; error: "none" | "choose" | "not_found" };

interface RegistryEntry {
  entity_id: string;
  unique_id: string;
  platform: string;
  config_entry_id?: string | null;
  device_id?: string | null;
}

export const DOMAIN = "trek";

function deviceName(
  hass: Pick<HomeAssistant, "devices">,
  deviceId: string | null,
  fallback: string,
): string {
  const device = deviceId ? hass.devices?.[deviceId] : undefined;
  return device?.name_by_user || device?.name || fallback;
}

function sorted(accounts: Map<string, TrekAccount>): TrekAccount[] {
  return [...accounts.values()].sort(
    (a, b) =>
      a.name.localeCompare(b.name) || a.entryId.localeCompare(b.entryId),
  );
}

/** Group full entity registry entries of the TREK platform by config entry. */
export function accountsFromRegistry(
  entries: RegistryEntry[],
  hass: Pick<HomeAssistant, "devices">,
): TrekAccount[] {
  const accounts = new Map<string, TrekAccount>();
  for (const entry of entries) {
    const entryId = entry.config_entry_id;
    if (entry.platform !== DOMAIN || !entryId) continue;
    const prefix = `${entryId}_`;
    if (!entry.unique_id.startsWith(prefix)) continue;
    const key = entry.unique_id.slice(prefix.length);
    if (!KNOWN.has(key)) continue;
    let account = accounts.get(entryId);
    if (!account) {
      account = { entryId, deviceId: null, name: entryId, entities: {} };
      accounts.set(entryId, account);
    }
    account.deviceId ??= entry.device_id ?? null;
    account.entities[key as EntityKey] = entry.entity_id;
  }
  for (const account of accounts.values()) {
    account.name = deviceName(hass, account.deviceId, account.name);
  }
  return sorted(accounts);
}

/**
 * Fallback for users who cannot list the full registry: the in-memory display
 * registry has the platform and the translation key, which equals the entity
 * key, but no unique ID.
 */
export function accountsFromDisplay(
  hass: Pick<HomeAssistant, "devices" | "entities">,
): TrekAccount[] {
  const accounts = new Map<string, TrekAccount>();
  for (const entity of Object.values(hass.entities ?? {})) {
    const key = entity?.translation_key;
    const deviceId = entity?.device_id;
    if (entity?.platform !== DOMAIN || !key || !KNOWN.has(key) || !deviceId) {
      continue;
    }
    const entryId = hass.devices?.[deviceId]?.config_entries?.[0] ?? deviceId;
    let account = accounts.get(entryId);
    if (!account) {
      account = {
        entryId,
        deviceId,
        name: deviceName(hass, deviceId, entryId),
        entities: {},
      };
      accounts.set(entryId, account);
    }
    account.entities[key as EntityKey] = entity.entity_id;
  }
  return sorted(accounts);
}

// Keyed by the display registry object, which the frontend replaces whenever
// the entity registry changes, so new or removed TREK entities are picked up.
const cache = new WeakMap<object, Promise<TrekAccount[]>>();

/** All TREK accounts, discovered through the entity registry. */
export function trekAccounts(hass: HomeAssistant): Promise<TrekAccount[]> {
  const key = hass.entities ?? hass;
  let pending = cache.get(key);
  if (!pending) {
    pending = hass
      .callWS<RegistryEntry[]>({ type: "config/entity_registry/list" })
      .then(
        (entries) => accountsFromRegistry(entries, hass),
        () => accountsFromDisplay(hass),
      );
    cache.set(key, pending);
  }
  return pending;
}

/** Pick the configured account, or the only one. */
export function selectAccount(
  accounts: TrekAccount[],
  target: AccountTarget,
): Selection {
  if (target.device || target.entry) {
    const account = accounts.find(
      (a) =>
        (!target.device || a.deviceId === target.device) &&
        (!target.entry || a.entryId === target.entry),
    );
    return account ? { account } : { error: "not_found" };
  }
  if (accounts.length === 1) return { account: accounts[0]! };
  return { error: accounts.length ? "choose" : "none" };
}

/**
 * Device for a new card from the picker. One account is picked automatically,
 * so a device is only preselected when there are several.
 */
export function stubDevice(hass?: HomeAssistant): string | undefined {
  const devices = new Set<string>();
  for (const entity of Object.values(hass?.entities ?? {})) {
    if (entity?.platform === DOMAIN && entity.device_id) {
      devices.add(entity.device_id);
    }
  }
  return devices.size > 1 ? [...devices].sort()[0] : undefined;
}
