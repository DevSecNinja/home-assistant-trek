import { css, html, nothing } from "lit";
import { assertInteger, TrekCard, type TrekCardConfig } from "../base";
import { dayKey, formatDay, formatTime } from "../format";
import { bookingEvents, groupByDay, typeIcon, type Booking } from "../model";
import type { TrekAccount } from "../registry";
import { cardStyles } from "../styles";
import type { CalendarEvent, HomeAssistant } from "../types";

export const DEFAULT_DAYS = 14;
export const DEFAULT_BOOKINGS = 8;
const REFRESH_MS = 15 * 60_000;

/** Timeline of upcoming bookings read from the TREK trips calendar. */
export class TrekBookingsCard extends TrekCard {
  static styles = [
    cardStyles,
    css`
      .day {
        display: flex;
        flex-direction: column;
        gap: 8px;
      }
      .day + .day {
        padding-top: var(--trek-gap);
        border-top: 1px solid var(--trek-divider);
      }
      .day h3 {
        margin: 0;
        font-size: var(--ha-font-size-s, 0.875rem);
        font-weight: var(--ha-font-weight-medium, 500);
        color: var(--trek-muted);
      }
      li {
        display: flex;
        gap: 12px;
        align-items: center;
      }
      li + li {
        margin-top: 8px;
      }
      .text {
        display: flex;
        flex-direction: column;
        min-width: 0;
        flex: 1;
      }
      .time {
        flex: none;
        font-variant-numeric: tabular-nums;
        text-align: end;
      }
    `,
  ];

  private bookings?: Booking[];
  private failed = false;
  private loadedFor?: string;
  private timer?: ReturnType<typeof setInterval>;
  private request = 0;

  static getStubConfig(hass?: HomeAssistant): TrekCardConfig {
    return TrekCard.stubConfig("custom:trek-bookings-card", hass);
  }

  protected validate(config: TrekCardConfig) {
    assertInteger(config, "days", 1, 365);
    assertInteger(config, "max_items", 1, 50);
  }

  connectedCallback(): void {
    super.connectedCallback();
    this.timer = setInterval(() => void this.load(), REFRESH_MS);
    if (this.loadedFor) void this.load();
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    clearInterval(this.timer);
  }

  getCardSize(): number {
    return 2 + Math.min(this.bookings?.length ?? 2, this.maxItems);
  }

  private get days() {
    return this.config?.days ?? DEFAULT_DAYS;
  }

  private get maxItems() {
    return this.config?.max_items ?? DEFAULT_BOOKINGS;
  }

  protected configChanged() {
    const calendar = this.account?.entities.trips;
    const key = `${calendar}|${this.days}`;
    if (calendar && key !== this.loadedFor) {
      this.loadedFor = key;
      this.bookings = undefined;
      void this.load();
    }
  }

  protected stateChanged(previous: HomeAssistant | undefined) {
    const calendar = this.account?.entities.trips;
    if (
      previous &&
      calendar &&
      previous.states[calendar] !== this.hass?.states[calendar]
    ) {
      void this.load();
    }
  }

  /** Fetch the calendar window through Home Assistant's REST API. */
  async load(): Promise<void> {
    const hass = this.hass;
    const calendar = this.account?.entities.trips;
    if (!hass || !calendar) return;
    const request = ++this.request;
    const start = new Date();
    const end = new Date(start.getTime() + this.days * 86_400_000);
    const query = new URLSearchParams({
      start: start.toISOString(),
      end: end.toISOString(),
    });
    try {
      const events = await hass.callApi<CalendarEvent[]>(
        "GET",
        `calendars/${calendar}?${query}`,
      );
      if (request !== this.request) return;
      this.bookings = bookingEvents(events, hass);
      this.failed = false;
    } catch {
      if (request !== this.request) return;
      this.failed = true;
    }
    this.requestUpdate();
  }

  protected defaultTitle() {
    return this.strings.bookingsTitle;
  }

  protected icon() {
    return "mdi:calendar-clock";
  }

  protected renderBody(hass: HomeAssistant, account: TrekAccount) {
    const s = this.strings;
    if (!account.entities.trips) return this.message(s.noCalendar);
    if (this.failed && !this.bookings) {
      return this.message(s.bookingsError, "mdi:alert-circle-outline", true);
    }
    if (!this.bookings) return this.message(s.loading, "mdi:timer-sand");
    // A failed refresh keeps the last bookings, marked as possibly outdated.
    const stale = this.failed
      ? this.message(s.bookingsStale, "mdi:alert-circle-outline", true)
      : nothing;
    if (!this.bookings.length) {
      return html`${stale}${this.message(
        s.noBookings(this.days),
        "mdi:calendar-blank-outline",
      )}`;
    }
    return html`${stale}${this.renderBookings(hass, this.bookings)}`;
  }

  private renderBookings(hass: HomeAssistant, bookings: Booking[]) {
    const s = this.strings;
    const shown = bookings.slice(0, this.maxItems);
    const hidden = bookings.length - shown.length;
    const groups = groupByDay(shown, (value) => dayKey(hass, value));
    return html`
      ${groups.map(
        (group) =>
          html`<section class="day">
            <h3>${formatDay(hass, group.day)}</h3>
            <ul>
              ${group.bookings.map((booking) => this.renderBooking(hass, booking))}
            </ul>
          </section>`,
      )}
      ${hidden > 0 ? html`<span class="muted small">${s.more(hidden)}</span>` : nothing}
    `;
  }

  private renderBooking(hass: HomeAssistant, booking: Booking) {
    const s = this.strings;
    const time = formatTime(hass, booking.start) || s.allDay;
    const details = [s.types[booking.type], booking.location]
      .filter(Boolean)
      .join(" · ");
    return html`<li>
      <span class="chip"
        ><ha-icon .icon=${typeIcon(booking.type)} aria-hidden="true"></ha-icon
      ></span>
      <span class="text">
        <span class="ellipsis">${booking.title}</span>
        <span class="muted small ellipsis">${details}</span>
      </span>
      <span class="time small">${time}</span>
    </li>`;
  }
}
