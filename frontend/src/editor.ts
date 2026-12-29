import { LitElement, css, html, nothing } from "lit";
import { fireEvent, type TrekCardConfig } from "./base";
import { DEFAULT_BOOKINGS, DEFAULT_DAYS } from "./cards/bookings";
import { DEFAULT_OPEN_ITEMS } from "./cards/packing";
import { strings, type Strings } from "./localize";
import { registryChanged, trekAccounts, type TrekAccount } from "./registry";
import type { HomeAssistant } from "./types";

type NumberField = "days" | "max_items";

const NUMBER_FIELDS: Record<string, [NumberField, number, number, number][]> = {
  "custom:trek-bookings-card": [
    ["days", DEFAULT_DAYS, 1, 365],
    ["max_items", DEFAULT_BOOKINGS, 1, 50],
  ],
  "custom:trek-packing-card": [["max_items", DEFAULT_OPEN_ITEMS, 1, 50]],
};

const MAP_CARD = "custom:trek-map-card";

const DEFAULT_TITLES: Record<
  string,
  "bookingsTitle" | "packingTitle" | "statsTitle" | "mapTitle"
> = {
  "custom:trek-bookings-card": "bookingsTitle",
  [MAP_CARD]: "mapTitle",
  "custom:trek-packing-card": "packingTitle",
  "custom:trek-stats-card": "statsTitle",
};

/** Visual editor shared by all TREK cards. */
export class TrekCardEditor extends LitElement {
  static styles = css`
    :host {
      display: block;
    }
    form {
      display: grid;
      gap: 16px;
    }
    label {
      display: grid;
      gap: 4px;
      font-size: var(--ha-font-size-s, 0.875rem);
      color: var(--secondary-text-color);
    }
    select,
    input {
      font: inherit;
      font-size: var(--ha-font-size-m, 1rem);
      color: var(--primary-text-color);
      background: var(
        --input-fill-color,
        var(--secondary-background-color, transparent)
      );
      border: 1px solid
        var(--input-outlined-idle-border-color, var(--divider-color));
      border-radius: var(--ha-border-radius-sm, 4px);
      padding: 10px 12px;
      min-height: 44px;
      box-sizing: border-box;
      width: 100%;
    }
    select:focus-visible,
    input:focus-visible {
      outline: 2px solid var(--primary-color);
      outline-offset: 1px;
    }
    .row {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
      gap: 16px;
    }
    p {
      margin: 0;
      color: var(--secondary-text-color);
      font-size: var(--ha-font-size-s, 0.875rem);
    }
    label.check {
      display: flex;
      align-items: center;
      gap: 8px;
      color: var(--primary-text-color);
      font-size: var(--ha-font-size-m, 1rem);
    }
    label.check input {
      width: 20px;
      height: 20px;
      min-height: 0;
      margin: 0;
      flex: none;
      accent-color: var(--primary-color);
    }
    fieldset {
      display: grid;
      gap: 8px;
      margin: 0;
      padding: 0;
      border: 0;
    }
    legend {
      padding: 0 0 4px;
      color: var(--secondary-text-color);
      font-size: var(--ha-font-size-s, 0.875rem);
    }
  `;

  private config?: TrekCardConfig;
  private accounts: TrekAccount[] = [];
  private _hass?: HomeAssistant;
  private pendingAccounts?: Promise<TrekAccount[]>;

  set hass(hass: HomeAssistant) {
    const previous = this._hass;
    const languageChanged = previous?.locale !== hass.locale;
    this._hass = hass;
    if (registryChanged(previous, hass)) {
      const pending = trekAccounts(hass);
      this.pendingAccounts = pending;
      void pending.then((accounts) => {
        if (this.pendingAccounts !== pending) return;
        this.accounts = accounts;
        this.requestUpdate();
      });
    }
    if (languageChanged) this.requestUpdate();
  }

  get hass(): HomeAssistant | undefined {
    return this._hass;
  }

  setConfig(config: TrekCardConfig): void {
    this.config = { ...config };
    this.requestUpdate();
  }

  private update_(changes: Partial<TrekCardConfig>) {
    const config: TrekCardConfig = { ...this.config!, ...changes };
    // An empty title hides the header, so only other fields drop when empty.
    for (const [key, value] of Object.entries(changes)) {
      if (value === undefined || (value === "" && key !== "title")) {
        delete config[key];
      }
    }
    this.config = config;
    fireEvent(this, "config-changed", { config });
    this.requestUpdate();
  }

  private selectAccount(event: Event) {
    const value = (event.target as HTMLSelectElement).value;
    const account = this.accounts.find(
      (a) => (a.deviceId ?? `entry:${a.entryId}`) === value,
    );
    this.update_({
      device: account?.deviceId ?? undefined,
      entry: account && !account.deviceId ? account.entryId : undefined,
    });
  }

  private setNumber(
    field: NumberField,
    min: number,
    max: number,
    event: Event,
  ) {
    const input = event.target as HTMLInputElement;
    if (input.value === "") {
      this.update_({ [field]: undefined });
      return;
    }
    const value = Number(input.value);
    if (Number.isInteger(value) && value >= min && value <= max) {
      this.update_({ [field]: value });
    }
  }

  protected render() {
    if (!this.config) return nothing;
    const s = strings(this._hass);
    const selected =
      this.config.device ??
      (this.config.entry ? `entry:${this.config.entry}` : "");
    const fields = NUMBER_FIELDS[this.config.type] ?? [];
    const placeholder = DEFAULT_TITLES[this.config.type];
    return html`<form @submit=${(e: Event) => e.preventDefault()}>
      <label
        >${s.account}
        <select @change=${this.selectAccount}>
          <option value="" ?selected=${!selected}>${s.automatic}</option>
          ${this.accounts.map((account) => {
            const value = account.deviceId ?? `entry:${account.entryId}`;
            return html`<option .value=${value} ?selected=${value === selected}>
              ${account.name}
            </option>`;
          })}
        </select>
      </label>
      <label
        >${s.title}
        <input
          type="text"
          .value=${this.config.title ?? ""}
          placeholder=${placeholder && this.config.title === undefined ? s[placeholder] : ""}
          @change=${(e: Event) =>
            this.update_({ title: (e.target as HTMLInputElement).value })}
        />
      </label>
      ${
        fields.length
          ? html`<div class="row">
              ${fields.map(
                ([field, fallback, min, max]) =>
                  html`<label
                    >${field === "days" ? s.days : s.maxItems}
                    <input
                      type="number"
                      inputmode="numeric"
                      min=${min}
                      max=${max}
                      step="1"
                      placeholder=${fallback}
                      .value=${this.config![field] === undefined ? "" : String(this.config![field])}
                      @change=${(e: Event) => this.setNumber(field, min, max, e)}
                    />
                  </label>`,
              )}
            </div>`
          : nothing
      }
      ${this.config.type === MAP_CARD ? this.renderMapFields(s) : nothing}
      <p>${s.editorHelp}</p>
    </form>`;
  }

  private checked(event: Event): boolean {
    return (event.target as HTMLInputElement).checked;
  }

  private renderMapFields(s: Strings) {
    const config = this.config!;
    const theme = (config.theme_mode as string | undefined) ?? "";
    const configured = (config.entities as string[] | undefined) ?? [];
    const states = this._hass?.states ?? {};
    const people = [
      ...new Set([
        ...Object.keys(states)
          .filter((id) => id.startsWith("person."))
          .sort(),
        ...configured,
      ]),
    ];
    const toggle = (id: string, on: boolean) => {
      const next = on
        ? [...configured.filter((entity) => entity !== id), id]
        : configured.filter((entity) => entity !== id);
      this.update_({ entities: next.length ? next : undefined });
    };
    return html`<label class="check"
        ><input
          type="checkbox"
          name="show_ideas"
          .checked=${config.show_ideas === true}
          @change=${(e: Event) =>
            this.update_({ show_ideas: this.checked(e) || undefined })}
        />${s.showIdeas}</label
      >
      <label class="check"
        ><input
          type="checkbox"
          name="show_transport"
          .checked=${config.show_transport !== false}
          @change=${(e: Event) =>
            this.update_({
              show_transport: this.checked(e) ? undefined : false,
            })}
        />${s.showTransport}</label
      >
      <label
        >${s.themeMode}
        <select
          name="theme_mode"
          @change=${(e: Event) =>
            this.update_({
              theme_mode: (e.target as HTMLSelectElement).value,
            })}
        >
          ${(
            [
              ["", s.themeAuto],
              ["light", s.themeLight],
              ["dark", s.themeDark],
            ] as const
          ).map(
            ([value, label]) =>
              html`<option .value=${value} ?selected=${value === theme}>
                ${label}
              </option>`,
          )}
        </select>
      </label>
      ${
        people.length
          ? html`<fieldset>
              <legend>${s.people}</legend>
              ${people.map((id) => {
                const name = states[id]?.attributes.friendly_name;
                return html`<label class="check"
                  ><input
                    type="checkbox"
                    name="entities"
                    .value=${id}
                    .checked=${configured.includes(id)}
                    @change=${(e: Event) => toggle(id, this.checked(e))}
                  />${typeof name === "string" && name ? name : id}</label
                >`;
              })}
            </fieldset>`
          : nothing
      }`;
  }
}
