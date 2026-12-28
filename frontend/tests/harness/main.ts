export {};

// Stubs for the Home Assistant elements the cards use. They load before the
// bundle so the cards render as they would inside Home Assistant.
class HaCard extends HTMLElement {
  connectedCallback() {
    this.style.display = "block";
    this.style.background = "var(--card-background-color)";
    this.style.borderRadius = "12px";
    this.style.border = "1px solid var(--divider-color)";
  }
}
class HaIcon extends HTMLElement {
  icon = "";
  connectedCallback() {
    const size = "var(--mdc-icon-size, 24px)";
    Object.assign(this.style, {
      display: "inline-block",
      width: size,
      height: size,
      borderRadius: "30%",
      background: "currentColor",
      opacity: "0.7",
    });
  }
}
customElements.define("ha-card", HaCard);
customElements.define("ha-icon", HaIcon);

const params = new URLSearchParams(location.search);
if (params.get("theme") === "dark")
  document.documentElement.classList.add("dark");

const { createHass } = await import("../fixtures/hass");
await import("../../../custom_components/trek/www/trek-cards.js");

type Accounts = ("oauth" | "apikey")[];
const accounts = (params.get("accounts")?.split(",").filter(Boolean) ?? [
  "oauth",
]) as Accounts;
const hass = createHass({
  accounts,
  language: params.get("lang") ?? "en",
  trip:
    (params.get("trip") as "travelling" | "upcoming" | "none" | null) ??
    "travelling",
});
const device = params.get("device") ?? undefined;
const container = document.getElementById("cards")!;
const cards = (params.get("cards") ?? "trip,bookings,stats,packing").split(",");

for (const name of cards) {
  const tag = name === "editor" ? "trek-card-editor" : `trek-${name}-card`;
  const element = document.createElement(tag) as HTMLElement & {
    hass: unknown;
    setConfig(config: object): void;
  };
  element.dataset.testid = name;
  element.setConfig({
    type: name === "editor" ? "custom:trek-bookings-card" : `custom:${tag}`,
    ...(device ? { device } : {}),
  });
  element.hass = hass;
  container.append(element);
}

Object.assign(window, { __hass: hass, __ready: true });
