import { LitElement, css, html, nothing } from "lit";
import { fireEvent, type TrekCardConfig } from "./base";
import { DEFAULT_BOOKINGS, DEFAULT_DAYS } from "./cards/bookings";
import { DEFAULT_OPEN_ITEMS } from "./cards/packing";
import { strings } from "./localize";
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

const DEFAULT_TITLES: Record<
  string,
  "bookingsTitle" | "packingTitle" | "statsTitle"
> = {
  "custom:trek-bookings-card": "bookingsTitle",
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
      <p>${s.editorHelp}</p>
    </form>`;
  }
}
