import { css, html } from "lit";
import { fireEvent, TrekCard, type TrekCardConfig } from "../base";
import { formatNumber } from "../format";
import { statsView, type StatTile } from "../model";
import type { TrekAccount } from "../registry";
import { cardStyles } from "../styles";
import type { HomeAssistant } from "../types";

/** Tiles with the lifetime travel statistics of a TREK account. */
export class TrekStatsCard extends TrekCard {
  static styles = [
    cardStyles,
    css`
      /* Rows fill the width, so a lone tile on a narrow card spans the row. */
      .tiles {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
      }
      button.tile {
        box-sizing: border-box;
        flex: 1 1
          calc((100% - (var(--trek-cols, 4) - 1) * 8px) / var(--trek-cols, 4));
        min-width: 88px;
        display: flex;
        flex-direction: column;
        align-items: flex-start;
        gap: 2px;
        padding: 12px;
        border-radius: var(--ha-card-border-radius, 12px);
        background: rgba(var(--trek-accent-rgb), 0.08);
        min-width: 0;
      }
      .tile ha-icon {
        color: var(--trek-accent);
        --mdc-icon-size: 20px;
        margin-bottom: 4px;
      }
      .value {
        font-size: var(--ha-font-size-xl, 1.375rem);
        font-weight: var(--ha-font-weight-bold, 600);
        font-variant-numeric: tabular-nums;
        line-height: 1.2;
      }
    `,
  ];

  static getStubConfig(hass?: HomeAssistant): TrekCardConfig {
    return TrekCard.stubConfig("custom:trek-stats-card", hass);
  }

  protected defaultTitle() {
    return this.strings.statsTitle;
  }

  protected icon() {
    return "mdi:earth";
  }

  protected renderBody(hass: HomeAssistant, account: TrekAccount) {
    const tiles = statsView(hass, account);
    if (!tiles.length) return this.message(this.strings.noStats);
    // At most four per row, spread evenly over the rows: 7 → 4 + 3, 5 → 3 + 2.
    const cols = Math.ceil(tiles.length / Math.ceil(tiles.length / 4));
    return html`<div class="tiles" style="--trek-cols: ${cols}">
      ${tiles.map((tile) => this.renderTile(hass, tile))}
    </div>`;
  }

  private renderTile(hass: HomeAssistant, tile: StatTile) {
    const label = this.strings.stats[tile.key];
    const value =
      tile.value === undefined
        ? "–"
        : formatNumber(hass, tile.value, { maximumFractionDigits: 0 });
    const unit = tile.unit ? ` ${tile.unit}` : "";
    return html`<button
      class="plain tile"
      type="button"
      @click=${() =>
        fireEvent(this, "hass-more-info", { entityId: tile.entityId })}
    >
      <ha-icon .icon=${tile.icon} aria-hidden="true"></ha-icon>
      <span class="value">${value}${unit}</span>
      <span class="muted small">${label}</span>
    </button>`;
  }
}
