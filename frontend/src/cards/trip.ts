import { html, nothing } from "lit";
import { css } from "lit";
import { TrekCard, type TrekCardConfig } from "../base";
import {
  formatDate,
  formatDateRange,
  formatMoney,
  formatRelative,
  formatTime,
  isThisYear,
} from "../format";
import { tripView, typeIcon, type Booking } from "../model";
import type { TrekAccount } from "../registry";
import { cardStyles } from "../styles";
import type { HomeAssistant } from "../types";

const TICK_MS = 60_000;

/** Hero card for the current trip, or else the next one. */
export class TrekTripCard extends TrekCard {
  static styles = [
    cardStyles,
    css`
      .hero {
        display: flex;
        flex-direction: column;
        gap: 4px;
      }
      .eyebrow {
        text-transform: uppercase;
        letter-spacing: 0.06em;
        font-size: var(--ha-font-size-xs, 0.75rem);
        font-weight: var(--ha-font-weight-bold, 600);
        color: var(--trek-muted);
      }
      .name {
        margin: 0;
        font-size: var(--ha-font-size-2xl, 1.5rem);
        font-weight: var(--ha-font-weight-bold, 600);
        line-height: 1.25;
        overflow-wrap: anywhere;
      }
      .countdown {
        display: flex;
        align-items: baseline;
        gap: 8px;
        flex-wrap: wrap;
      }
      .big {
        font-size: var(--ha-font-size-3xl, 2rem);
        font-weight: var(--ha-font-weight-bold, 600);
        line-height: 1.1;
      }
      .progress {
        display: flex;
        flex-direction: column;
        gap: 6px;
      }
      .progress .labels {
        display: flex;
        justify-content: space-between;
        gap: 8px;
      }
      .facts {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
        gap: 8px 16px;
        margin: 0;
      }
      .facts dt {
        font-size: var(--ha-font-size-xs, 0.75rem);
        color: var(--trek-muted);
      }
      .facts dd {
        margin: 0;
        display: flex;
        flex-direction: column;
        font-weight: var(--ha-font-weight-medium, 500);
      }
      .facts dd span {
        white-space: nowrap;
      }
      .booking {
        display: flex;
        gap: 12px;
        align-items: center;
        padding-top: var(--trek-gap);
        border-top: 1px solid var(--trek-divider);
      }
      .booking .text {
        display: flex;
        flex-direction: column;
        min-width: 0;
      }
    `,
  ];

  private timer?: ReturnType<typeof setInterval>;

  static getStubConfig(hass?: HomeAssistant): TrekCardConfig {
    return TrekCard.stubConfig("custom:trek-trip-card", hass);
  }

  connectedCallback(): void {
    super.connectedCallback();
    this.timer = setInterval(() => this.requestUpdate(), TICK_MS);
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    clearInterval(this.timer);
  }

  getCardSize(): number {
    return 4;
  }

  protected defaultTitle() {
    return "";
  }

  protected icon() {
    return "mdi:bag-suitcase";
  }

  protected renderBody(hass: HomeAssistant, account: TrekAccount) {
    const s = this.strings;
    const view = tripView(hass, account);
    if (view.mode === "none") {
      return html`<div class="hero">
        <span class="eyebrow">${s.tripTitle}</span>
        <p class="name">${s.noTrip}</p>
        ${
          view.lastTrip !== undefined && view.daysSince !== undefined
            ? html`<span class="muted"
                >${s.sinceLastTrip(view.daysSince, view.lastTrip)}</span
              >`
            : nothing
        }
        <span class="muted">${s.noTripHint}</span>
      </div>`;
    }
    const range = formatDateRange(hass, view.start, view.end);
    let status;
    if (view.mode === "current") {
      const percent = Math.round((view.progress ?? 0) * 100);
      status =
        view.day !== undefined && view.daysTotal
          ? html`<div class="progress">
              <div class="labels">
                <span class="big">${s.dayOf(view.day, view.daysTotal)}</span>
              </div>
              <div
                class="bar"
                role="progressbar"
                aria-label=${s.tripProgress}
                aria-valuemin="0"
                aria-valuemax=${view.daysTotal}
                aria-valuenow=${view.day}
                aria-valuetext=${s.dayOf(view.day, view.daysTotal)}
              >
                <span style="width: ${percent}%"></span>
              </div>
            </div>`
          : nothing;
    } else {
      const days = view.daysUntil;
      const label =
        days === undefined
          ? ""
          : days <= 0
            ? s.today
            : days === 1
              ? s.tomorrow
              : s.inDays(days);
      status = label
        ? html`<div class="countdown"><span class="big">${label}</span></div>`
        : nothing;
    }
    const now = new Date();
    const moment = (value: unknown): [string, string] => [
      formatDate(hass, value, !isThisYear(hass, value, now)),
      formatTime(hass, value),
    ];
    const facts = [
      view.departure ? [s.departure, ...moment(view.departure)] : undefined,
      view.return ? [s.return, ...moment(view.return)] : undefined,
      view.budget
        ? [
            s.budget,
            formatMoney(hass, view.budget.amount, view.budget.currency),
            "",
          ]
        : undefined,
    ].filter((fact): fact is string[] => fact !== undefined);
    return html`
      <div class="hero">
        <span class="eyebrow"
          >${view.mode === "current" ? s.currentTrip : s.nextTrip}</span
        >
        <p class="name">${view.name}</p>
        ${range ? html`<span class="muted">${range}</span>` : nothing}
      </div>
      ${status}
      ${
        facts.length
          ? html`<dl class="facts">
              ${facts.map(
                ([label, value, time]) =>
                  html`<div>
                    <dt>${label}</dt>
                    <dd>
                      <span>${value}</span>${
                        time
                          ? html`<span class="muted small">${time}</span>`
                          : nothing
                      }
                    </dd>
                  </div>`,
              )}
            </dl>`
          : nothing
      }
      ${view.nextBooking ? this.renderBooking(hass, view.nextBooking) : nothing}
    `;
  }

  private renderBooking(hass: HomeAssistant, booking: Booking) {
    const s = this.strings;
    const when = [
      formatDate(hass, booking.start, false),
      formatTime(hass, booking.start),
    ]
      .filter(Boolean)
      .join(" ");
    const relative = formatRelative(hass, booking.start, new Date());
    return html`<div class="booking">
      <span class="chip"
        ><ha-icon .icon=${typeIcon(booking.type)} aria-hidden="true"></ha-icon
      ></span>
      <div class="text">
        <span class="muted small"
          >${s.nextBooking} · ${s.types[booking.type]}</span
        >
        <span class="ellipsis">${booking.title}</span>
        <span class="muted small"
          >${when}
          (${relative})${booking.location ? html` · ${booking.location}` : nothing}</span
        >
      </div>
    </div>`;
  }
}
