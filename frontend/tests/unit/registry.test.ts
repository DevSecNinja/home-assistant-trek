import { describe, expect, it } from "vitest";
import {
  accountsFromDisplay,
  registryChanged,
  selectAccount,
  stubDevice,
  trekAccounts,
} from "../../src/registry";
import { APIKEY, createHass, OAUTH } from "../fixtures/hass";

describe("trekAccounts", () => {
  it("groups registry entries by config entry and derives keys from the unique ID", async () => {
    const hass = createHass({ accounts: ["oauth", "apikey"] });
    const accounts = await trekAccounts(hass);
    expect(accounts.map((a) => [a.name, a.entryId, a.deviceId])).toEqual([
      ["TREK admin", OAUTH.entry, OAUTH.device],
      ["TREK demo", APIKEY.entry, APIKEY.device],
    ]);
    expect(accounts[0]!.entities.trip_status).toBe(
      "sensor.trek_admin_trip_status",
    );
    expect(accounts[0]!.entities.trips).toBe("calendar.trek_admin_trips");
    expect(accounts[1]!.entities.packing).toBeUndefined();
    // The look-alike sensor of another platform is not picked up.
    expect(JSON.stringify(accounts)).not.toContain("lookalike");
  });

  it("follows renamed entity IDs because discovery uses the unique ID", async () => {
    const hass = createHass();
    const entries = (await hass.callWS<Record<string, unknown>[]>({
      type: "config/entity_registry/list",
    })) as { entity_id: string }[];
    entries[0]!.entity_id = "sensor.my_holiday_status";
    const accounts = await trekAccounts({ ...hass, entities: {} });
    expect(accounts[0]!.entities.trip_status).toBe("sensor.my_holiday_status");
  });

  it("caches per registry and falls back to the display registry", async () => {
    const hass = createHass({ registryDenied: true });
    const first = trekAccounts(hass);
    expect(trekAccounts(hass)).toBe(first);
    const accounts = await first;
    expect(accounts).toHaveLength(1);
    expect(accounts[0]!.entryId).toBe(OAUTH.entry);
    expect(accounts[0]!.entities.packing).toBe("todo.trek_admin_packing");
  });

  it("skips disabled entities", async () => {
    const hass = createHass();
    const registry = (await hass.callWS({
      type: "config/entity_registry/list",
    })) as { unique_id: string; disabled_by?: string | null }[];
    for (const entry of registry) {
      if (entry.unique_id.endsWith("_trips")) entry.disabled_by = "user";
    }
    const [account] = await trekAccounts(hass);
    expect(account!.entities.trips).toBeUndefined();
    expect(account!.entities.trip_status).toBe("sensor.trek_admin_trip_status");
  });

  it("renames accounts when the device registry changes, without listing again", async () => {
    const hass = createHass();
    // Devices that have not loaded yet leave the entry ID as the name.
    const early = { ...hass, devices: {} };
    expect((await trekAccounts(early))[0]!.name).toBe(OAUTH.entry);
    const renamed = {
      ...hass,
      devices: {
        [OAUTH.device]: { ...hass.devices![OAUTH.device]!, name_by_user: "Me" },
      },
    };
    expect(registryChanged(early, renamed)).toBe(true);
    expect((await trekAccounts(renamed))[0]!.name).toBe("Me");
    expect(
      hass.calls.ws.filter((m) => m.type === "config/entity_registry/list"),
    ).toHaveLength(1);
    expect(registryChanged(renamed, { ...renamed, states: {} })).toBe(false);
    expect(registryChanged(undefined, renamed)).toBe(true);
    // Without the display registries the hass object itself keys the cache.
    const bare = { ...hass, entities: undefined, devices: undefined };
    expect(trekAccounts(bare)).toBe(trekAccounts(bare));
    expect((await trekAccounts(bare))[0]!.name).toBe(OAUTH.entry);
  });

  it("uses the device ID when a device has no config entries in the display fallback", () => {
    const hass = createHass();
    hass.devices = {};
    const [account] = accountsFromDisplay(hass);
    expect(account!.entryId).toBe(OAUTH.device);
    expect(account!.name).toBe(OAUTH.device);
    expect(accountsFromDisplay({})).toEqual([]);
    const ignored = accountsFromDisplay({
      entities: {
        a: { entity_id: "sensor.a", platform: "trek", device_id: "d" },
        b: {
          entity_id: "sensor.b",
          platform: "trek",
          translation_key: "nope",
          device_id: "d",
        },
        c: {
          entity_id: "sensor.c",
          platform: "trek",
          translation_key: "trip_status",
        },
        d: {
          entity_id: "sensor.d",
          platform: "demo",
          translation_key: "trip_status",
          device_id: "d",
        },
        e: undefined,
      },
    });
    expect(ignored).toEqual([]);
  });
});

describe("selectAccount", () => {
  it("auto-picks the only account and asks to choose between several", async () => {
    const one = await trekAccounts(createHass());
    expect(selectAccount(one, {}).account?.entryId).toBe(OAUTH.entry);
    const two = await trekAccounts(
      createHass({ accounts: ["oauth", "apikey"] }),
    );
    expect(selectAccount(two, {}).error).toBe("choose");
    expect(selectAccount([], {}).error).toBe("none");
    expect(selectAccount(two, { device: APIKEY.device }).account?.entryId).toBe(
      APIKEY.entry,
    );
    expect(selectAccount(two, { entry: OAUTH.entry }).account?.deviceId).toBe(
      OAUTH.device,
    );
    expect(selectAccount(two, { device: "gone" }).error).toBe("not_found");
  });

  it("preselects a device for new cards only when there are several", () => {
    expect(stubDevice(createHass())).toBeUndefined();
    expect(stubDevice(createHass({ accounts: ["oauth", "apikey"] }))).toBe(
      APIKEY.device,
    );
    expect(stubDevice()).toBeUndefined();
  });
});
