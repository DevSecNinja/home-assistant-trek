import { afterEach, describe, expect, it } from "vitest";
import { APIKEY, createHass, OAUTH } from "../fixtures/hass";
import { settle } from "./helpers";

type Editor = HTMLElement & {
  hass?: ReturnType<typeof createHass>;
  setConfig(config: Record<string, unknown>): void;
};

async function editor(
  config: Record<string, unknown>,
  hass = createHass({ accounts: ["oauth", "apikey"] }),
) {
  const element = document.createElement("trek-card-editor") as Editor;
  element.hass = hass;
  element.setConfig(config);
  document.body.append(element);
  await settle(element);
  const changes: Record<string, unknown>[] = [];
  element.addEventListener("config-changed", (e) =>
    changes.push((e as CustomEvent).detail.config),
  );
  return { element, changes, root: element.shadowRoot! };
}

function change(input: HTMLInputElement | HTMLSelectElement, value: string) {
  input.value = value;
  input.dispatchEvent(new Event("change"));
}

afterEach(() => {
  document.body.innerHTML = "";
});

describe("trek-card-editor", () => {
  it("chooses the account by device and sets a title", async () => {
    const { root, changes } = await editor({ type: "custom:trek-trip-card" });
    const select = root.querySelector("select")!;
    const options = [...select.options].map((o) => o.textContent!.trim());
    expect(options).toEqual([
      "Automatic (only account)",
      "TREK admin",
      "TREK demo",
    ]);
    change(select, APIKEY.device);
    expect(changes.at(-1)).toEqual({
      type: "custom:trek-trip-card",
      device: APIKEY.device,
    });
    change(select, "");
    expect(changes.at(-1)).toEqual({ type: "custom:trek-trip-card" });
    const title = root.querySelector<HTMLInputElement>('input[type="text"]')!;
    change(title, "Holiday");
    expect(changes.at(-1)).toMatchObject({ title: "Holiday" });
    expect(root.querySelector('input[type="number"]')).toBeNull();
  });

  it("edits days and item limits for the bookings card and ignores invalid numbers", async () => {
    const { root, changes } = await editor({
      type: "custom:trek-bookings-card",
      device: OAUTH.device,
      days: 30,
    });
    const [days, max] = [
      ...root.querySelectorAll<HTMLInputElement>('input[type="number"]'),
    ];
    expect(days!.value).toBe("30");
    expect(max!.placeholder).toBe("8");
    expect(
      root.querySelector<HTMLInputElement>('input[type="text"]')!.placeholder,
    ).toBe("Upcoming bookings");
    change(max!, "5");
    expect(changes.at(-1)).toMatchObject({ days: 30, max_items: 5 });
    change(days!, "0");
    change(days!, "2.5");
    expect(changes).toHaveLength(1);
    change(days!, "");
    expect(changes.at(-1)).not.toHaveProperty("days");
  });

  it("selects an account without a device by its entry, in Dutch", async () => {
    const hass = createHass({ language: "nl" });
    const registry = (await hass.callWS({
      type: "config/entity_registry/list",
    })) as { device_id?: string | null }[];
    for (const entry of registry) entry.device_id = null;
    const { root, changes, element } = await editor(
      { type: "custom:trek-packing-card", entry: OAUTH.entry },
      { ...hass, entities: {} } as ReturnType<typeof createHass>,
    );
    expect(root.textContent).toContain("TREK-account");
    expect(root.querySelectorAll('input[type="number"]')).toHaveLength(1);
    const select = root.querySelector("select")!;
    expect(select.value).toBe(`entry:${OAUTH.entry}`);
    change(select, `entry:${OAUTH.entry}`);
    expect(changes.at(-1)).toEqual({
      type: "custom:trek-packing-card",
      entry: OAUTH.entry,
    });
    expect(element.hass).toBeDefined();
    const form = root.querySelector("form")!;
    const submit = new Event("submit", { cancelable: true });
    form.dispatchEvent(submit);
    expect(submit.defaultPrevented).toBe(true);
    element.hass = { ...element.hass!, locale: { language: "en" } };
    await settle(element);
    expect(root.textContent).toContain("TREK account");
  });

  it("edits the map options and the people to show", async () => {
    const hass = createHass();
    const people = {
      ...hass,
      states: {
        ...hass.states,
        "person.sam": {
          entity_id: "person.sam",
          state: "home",
          attributes: { friendly_name: "Sam" },
        },
        "person.alex": {
          entity_id: "person.alex",
          state: "home",
          attributes: {},
        },
      },
    } as ReturnType<typeof createHass>;
    const { root, changes, element } = await editor(
      { type: "custom:trek-map-card", entities: ["device_tracker.van"] },
      people,
    );
    const input = (name: string) =>
      root.querySelector<HTMLInputElement>(`input[name="${name}"]`)!;
    const toggle = (box: HTMLInputElement, on: boolean) => {
      box.checked = on;
      box.dispatchEvent(new Event("change"));
    };
    expect(input("show_ideas").checked).toBe(false);
    expect(input("show_transport").checked).toBe(true);
    const boxes = [
      ...root.querySelectorAll<HTMLInputElement>('input[name="entities"]'),
    ];
    expect(boxes.map((b) => [b.value, b.checked])).toEqual([
      ["person.alex", false],
      ["person.sam", false],
      ["device_tracker.van", true],
    ]);
    expect(root.querySelector("fieldset")!.textContent).toContain("Sam");
    expect(root.querySelector("fieldset")!.textContent).toContain(
      "person.alex",
    );

    toggle(input("show_ideas"), true);
    expect(changes.at(-1)).toMatchObject({ show_ideas: true });
    toggle(input("show_ideas"), false);
    expect(changes.at(-1)).not.toHaveProperty("show_ideas");
    toggle(input("show_transport"), false);
    expect(changes.at(-1)).toMatchObject({ show_transport: false });
    toggle(input("show_transport"), true);
    expect(changes.at(-1)).not.toHaveProperty("show_transport");

    const theme = root.querySelector<HTMLSelectElement>(
      'select[name="theme_mode"]',
    )!;
    change(theme, "dark");
    expect(changes.at(-1)).toMatchObject({ theme_mode: "dark" });
    change(theme, "");
    expect(changes.at(-1)).not.toHaveProperty("theme_mode");

    toggle(boxes[1]!, true);
    expect(changes.at(-1)!.entities).toEqual([
      "device_tracker.van",
      "person.sam",
    ]);
    await settle(element);
    toggle(
      root.querySelector<HTMLInputElement>(
        'input[value="device_tracker.van"]',
      )!,
      false,
    );
    expect(changes.at(-1)!.entities).toEqual(["person.sam"]);
    await settle(element);
    toggle(
      root.querySelector<HTMLInputElement>('input[value="person.sam"]')!,
      false,
    );
    expect(changes.at(-1)).not.toHaveProperty("entities");
  });

  it("leaves out the people without person entities", async () => {
    const { root } = await editor(
      { type: "custom:trek-map-card", theme_mode: "light" },
      createHass(),
    );
    expect(root.querySelector("fieldset")).toBeNull();
    expect(
      root.querySelector<HTMLSelectElement>('select[name="theme_mode"]')!.value,
    ).toBe("light");
  });

  it("keeps an empty title, which hides the header", async () => {
    const { root, changes, element } = await editor({
      type: "custom:trek-stats-card",
      title: "Stats",
    });
    const title = root.querySelector<HTMLInputElement>('input[type="text"]')!;
    change(title, "");
    expect(changes.at(-1)).toEqual({
      type: "custom:trek-stats-card",
      title: "",
    });
    await settle(element);
    // No default title as placeholder: the header is hidden, not defaulted.
    expect(title.placeholder).toBe("");
  });

  it("refreshes account names when the device registry changes", async () => {
    const hass = createHass();
    const { root, element } = await editor({ type: "custom:trek-trip-card" }, {
      ...hass,
      devices: {},
    } as ReturnType<typeof createHass>);
    const names = () =>
      [...root.querySelectorAll("option")].map((o) => o.textContent!.trim());
    expect(names()).toContain(OAUTH.entry);
    // A registry update that is overtaken by the next one is ignored.
    element.hass = { ...hass, devices: {} } as ReturnType<typeof createHass>;
    element.hass = {
      ...hass,
      devices: {
        [OAUTH.device]: { ...hass.devices![OAUTH.device]!, name_by_user: "Me" },
      },
    } as ReturnType<typeof createHass>;
    await settle(element);
    expect(names()).toContain("Me");
  });

  it("renders nothing before it has a config", async () => {
    const element = document.createElement("trek-card-editor") as Editor;
    document.body.append(element);
    await settle(element);
    expect(element.shadowRoot!.textContent!.trim()).toBe("");
  });
});
