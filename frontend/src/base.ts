import {
  LitElement,
  html,
  nothing,
  type CSSResultGroup,
  type TemplateResult,
} from "lit";
import { strings, type Strings } from "./localize";
import { accountUnavailable } from "./model";
import {
  registryChanged,
  selectAccount,
  stubDevice,
  trekAccounts,
  type Selection,
  type TrekAccount,
} from "./registry";
import { cardStyles } from "./styles";
import type { HomeAssistant, LovelaceCardConfig } from "./types";

export interface TrekCardConfig extends LovelaceCardConfig {
  device?: string;
  entry?: string;
  title?: string;
  days?: number;
  max_items?: number;
}

export function assertString(config: TrekCardConfig, key: string) {
  const value = config[key];
  if (value !== undefined && typeof value !== "string") {
    throw new Error(`"${key}" must be a string`);
  }
}

export function assertBoolean(config: TrekCardConfig, key: string) {
  const value = config[key];
  if (value !== undefined && typeof value !== "boolean") {
    throw new Error(`"${key}" must be true or false`);
  }
}

export function assertInteger(
  config: TrekCardConfig,
  key: string,
  min: number,
  max: number,
) {
  const value = config[key];
  if (
    value !== undefined &&
    (typeof value !== "number" ||
      !Number.isInteger(value) ||
      value < min ||
      value > max)
  ) {
    throw new Error(`"${key}" must be a whole number from ${min} to ${max}`);
  }
}

export function fireEvent(node: HTMLElement, type: string, detail: unknown) {
  node.dispatchEvent(
    new CustomEvent(type, { detail, bubbles: true, composed: true }),
  );
}

/**
 * Shared behaviour of the TREK cards: configuration, account discovery and
 * rendering only when one of the card's own entities changes.
 */
export abstract class TrekCard extends LitElement {
  static styles: CSSResultGroup = cardStyles;

  protected config?: TrekCardConfig;
  protected accounts?: TrekAccount[];
  private _hass?: HomeAssistant;
  private pendingAccounts?: Promise<TrekAccount[]>;

  static getConfigElement(): HTMLElement {
    return document.createElement("trek-card-editor");
  }

  static stubConfig(type: string, hass?: HomeAssistant): TrekCardConfig {
    const device = stubDevice(hass);
    return device ? { type, device } : { type };
  }

  setConfig(config: TrekCardConfig): void {
    if (!config || typeof config !== "object") {
      throw new Error("Invalid configuration");
    }
    assertString(config, "device");
    assertString(config, "entry");
    assertString(config, "title");
    this.validate(config);
    this.config = { ...config };
    this.configChanged();
    this.requestUpdate();
  }

  protected validate(_config: TrekCardConfig): void {}

  set hass(hass: HomeAssistant) {
    const previous = this._hass;
    this._hass = hass;
    if (registryChanged(previous, hass)) {
      const pending = trekAccounts(hass);
      this.pendingAccounts = pending;
      void pending.then((accounts) => {
        if (this.pendingAccounts !== pending) return;
        this.accounts = accounts;
        this.configChanged();
        this.requestUpdate();
      });
    }
    if (!previous || this.changed(previous, hass)) {
      this.stateChanged(previous);
      this.requestUpdate();
    }
  }

  get hass(): HomeAssistant | undefined {
    return this._hass;
  }

  protected get strings(): Strings {
    return strings(this._hass);
  }

  protected get selection(): Selection | undefined {
    if (!this.accounts || !this.config) return undefined;
    return selectAccount(this.accounts, this.config);
  }

  protected get account(): TrekAccount | undefined {
    return this.selection?.account;
  }

  private changed(previous: HomeAssistant, hass: HomeAssistant): boolean {
    if (
      previous.locale !== hass.locale ||
      previous.language !== hass.language
    ) {
      return true;
    }
    const account = this.account;
    if (!account) return false;
    return Object.values(account.entities).some(
      (id) => previous.states[id] !== hass.states[id],
    );
  }

  /** Hook for cards that load data when the account or config changes. */
  protected configChanged(): void {}

  /** Hook for cards that reload data when one of their entities changes. */
  protected stateChanged(_previous: HomeAssistant | undefined): void {}

  getCardSize(): number {
    return 3;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  protected abstract defaultTitle(): string;
  protected abstract icon(): string;
  protected abstract renderBody(
    hass: HomeAssistant,
    account: TrekAccount,
  ): TemplateResult | typeof nothing;

  protected message(
    text: string,
    icon = "mdi:information-outline",
    warning = false,
  ) {
    return html`<p class="message ${warning ? "warning" : ""}" role="status">
      <ha-icon .icon=${icon} aria-hidden="true"></ha-icon><span>${text}</span>
    </p>`;
  }

  protected render() {
    const hass = this._hass;
    if (!hass || !this.config) return nothing;
    const s = this.strings;
    const title = this.config.title ?? this.defaultTitle();
    const selection = this.selection;
    let body: TemplateResult | typeof nothing;
    if (!selection) {
      body = this.message(s.loading, "mdi:timer-sand");
    } else if (selection.error) {
      const text = {
        none: s.noAccount,
        choose: s.chooseAccount,
        not_found: s.accountNotFound,
      }[selection.error];
      body = this.message(text, "mdi:alert-circle-outline", true);
    } else if (accountUnavailable(hass, selection.account)) {
      body = this.message(s.unavailable, "mdi:cloud-off-outline", true);
    } else {
      body = this.renderBody(hass, selection.account);
    }
    return html`<ha-card>
      ${
        title
          ? html`<h2 class="header">
              <ha-icon .icon=${this.icon()} aria-hidden="true"></ha-icon
              >${title}
            </h2>`
          : nothing
      }
      ${body}
    </ha-card>`;
  }
}
