import { css, html, nothing } from "lit";
import { assertBoolean, TrekCard, type TrekCardConfig } from "../base";
import {
  formatClock,
  formatDate,
  formatDateRange,
  formatDay,
  formatTime,
} from "../format";
import type { Strings } from "../localize";
import type { TrekAccount } from "../registry";
import { cardStyles } from "../styles";
import {
  fade,
  mapLayers,
  parseTripMap,
  type MapLayers,
  type MapLine,
  type MapLinePoint,
  type MapMarker,
  type MarkerKind,
  type TripMap,
} from "../tripmap";
import type { HomeAssistant } from "../types";

export const THEME_MODES = ["auto", "light", "dark"] as const;
export const SUBSCRIBE_TYPE = "trek/trip_map/subscribe";
const LOAD_TIMEOUT_MS = 15_000;
const MAX_ZOOM = 15;

interface CardHelpers {
  createCardElement(config: Record<string, unknown>): HTMLElement;
}

declare global {
  interface Window {
    loadCardHelpers?: () => Promise<CardHelpers>;
  }
}

type LatLng = [number, number];

/** A location of `ha-map`'s `editableLocations`, drawn as a static marker. */
export interface MapLocation {
  id: string;
  location: LatLng;
  element: HTMLElement;
  elementSize: [number, number];
  title: string;
  activatable: boolean;
  fit: boolean;
}

/** A line of `ha-map`'s `paths`. */
export interface MapPath {
  name: string;
  color: string;
  points: { point: LatLng; timestamp: Date }[];
}

/** The part of Home Assistant's internal `ha-map` element the card uses. */
export interface HaMapElement extends HTMLElement {
  entities?: string[];
  paths?: MapPath[];
  editableLocations?: MapLocation[];
  themeMode?: string;
  fitBounds?(points: LatLng[], options?: { zoom?: number; pad?: number }): void;
}

let loading: Promise<boolean> | undefined;

/**
 * Home Assistant lazy-loads `ha-map` with its own map card. Creating a map
 * card through the card helpers loads the element; that card is never shown.
 */
export function loadHaMap(timeout = LOAD_TIMEOUT_MS): Promise<boolean> {
  if (customElements.get("ha-map")) return Promise.resolve(true);
  loading ??= (async () => {
    try {
      const helpers = await window.loadCardHelpers?.();
      helpers?.createCardElement({ type: "map", entities: ["zone.home"] });
    } catch {
      // Waiting for the element below decides.
    }
    let timer: ReturnType<typeof setTimeout> | undefined;
    const ready = await Promise.race([
      customElements.whenDefined("ha-map").then(() => true),
      new Promise<boolean>((resolve) => {
        timer = setTimeout(() => resolve(false), timeout);
      }),
    ]);
    clearTimeout(timer);
    if (!ready) loading = undefined;
    return ready;
  })();
  return loading;
}

const SIZES: Record<MarkerKind, number> = {
  place: 24,
  stay: 26,
  idea: 20,
  transport: 22,
};

/**
 * Marker elements live inside `ha-map`'s shadow root, out of reach of the
 * card's styles, so they carry their own inline styles.
 */
export function markerElement(marker: MapMarker): HTMLElement {
  const size = SIZES[marker.kind] + (marker.today ? 6 : 0);
  const element = document.createElement("div");
  element.className = `trek-marker trek-marker-${marker.kind}`;
  const shadow = "0 1px 4px rgba(0, 0, 0, 0.45)";
  Object.assign(element.style, {
    boxSizing: "border-box",
    width: `${size}px`,
    height: `${size}px`,
    borderRadius: "50%",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    background: marker.color,
    color: "#fff",
    border: "2px solid #fff",
    boxShadow: marker.today
      ? `0 0 0 4px ${fade(marker.color, 0.35)}, ${shadow}`
      : shadow,
    font: `600 ${marker.today ? 14 : 12}px/1 var(--ha-font-family-body, sans-serif)`,
    opacity: marker.faded ? "0.5" : "1",
    cursor: "pointer",
  });
  if (marker.icon) {
    const icon = document.createElement("ha-icon") as HTMLElement & {
      icon: string;
    };
    icon.icon = marker.icon;
    icon.style.setProperty("--mdc-icon-size", `${size - 10}px`);
    icon.style.display = "flex";
    element.append(icon);
  } else {
    element.textContent = marker.label ?? "";
  }
  return element;
}

/** Points need a timestamp for `ha-map`'s line tooltips. */
function timestamp(point: MapLinePoint): Date {
  let value = point.date;
  if (value && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
    const clock = /^(\d{1,2}):(\d{2})/.exec(point.time ?? "");
    value = `${value}T${clock ? `${clock[1]!.padStart(2, "0")}:${clock[2]}` : "12:00"}`;
  }
  const date = new Date(value ?? Number.NaN);
  return Number.isNaN(date.getTime()) ? new Date(0) : date;
}

function lineName(s: Strings, line: MapLine): string {
  if (line.transport) return line.transport.title;
  const day = line.day!;
  return day.title
    ? `${s.day(day.day_number)}: ${day.title}`
    : s.day(day.day_number);
}

function safeUrl(url: string | null | undefined): string | undefined {
  return url && /^https?:\/\//i.test(url) ? url : undefined;
}

interface Drawn {
  data: TripMap;
  showIdeas: boolean;
  showTransport: boolean;
  strings: Strings;
  layers: MapLayers;
  locations: MapLocation[];
  paths: MapPath[];
}

/** The current trip, or else the next one, on Home Assistant's map. */
export class TrekMapCard extends TrekCard {
  static styles = [
    cardStyles,
    css`
      .summary {
        display: flex;
        flex-wrap: wrap;
        align-items: baseline;
        gap: 4px 8px;
      }
      .summary strong {
        font-weight: var(--ha-font-weight-medium, 500);
      }
      .map {
        position: relative;
        border-radius: var(--ha-card-border-radius, 12px);
        overflow: hidden;
      }
      ha-map {
        display: block;
        height: 320px;
      }
      .popup {
        position: absolute;
        inset: auto 8px 8px 8px;
        z-index: 1000;
        display: flex;
        flex-direction: column;
        gap: 2px;
        padding: 12px 40px 12px 12px;
        border-radius: var(--ha-card-border-radius, 12px);
        background: var(--card-background-color, #fff);
        color: var(--primary-text-color, #212121);
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.3);
      }
      .popup h3 {
        margin: 0;
        font-size: var(--ha-font-size-m, 1rem);
        font-weight: var(--ha-font-weight-medium, 500);
      }
      .popup a {
        color: var(--trek-accent);
        margin-top: 4px;
      }
      .popup button.close {
        position: absolute;
        top: 4px;
        right: 4px;
        display: flex;
        align-items: center;
        justify-content: center;
        width: 36px;
        height: 36px;
        border-radius: 50%;
      }
      .legend {
        display: flex;
        flex-wrap: wrap;
        gap: 4px 12px;
      }
      .legend li {
        display: flex;
        align-items: center;
        gap: 6px;
      }
      .legend li.faded {
        opacity: 0.6;
      }
      .legend li.today {
        font-weight: var(--ha-font-weight-bold, 600);
      }
      .dot {
        width: 10px;
        height: 10px;
        border-radius: 50%;
        flex: none;
      }
    `,
  ];

  private data?: TripMap;
  private failed = false;
  private entryId?: string;
  private subscription?: Promise<() => Promise<void> | void>;
  private request = 0;
  private mapReady?: boolean;
  private selected?: string;
  private drawn?: Drawn;
  private fitted?: { key: string; map: Element };

  static getStubConfig(hass?: HomeAssistant): TrekCardConfig {
    return TrekCard.stubConfig("custom:trek-map-card", hass);
  }

  protected validate(config: TrekCardConfig) {
    assertBoolean(config, "show_ideas");
    assertBoolean(config, "show_transport");
    const theme = config.theme_mode;
    if (
      theme !== undefined &&
      !THEME_MODES.includes(theme as (typeof THEME_MODES)[number])
    ) {
      throw new Error(`"theme_mode" must be auto, light or dark`);
    }
    const entities = config.entities;
    if (
      entities !== undefined &&
      (!Array.isArray(entities) ||
        entities.some((entity) => typeof entity !== "string"))
    ) {
      throw new Error(`"entities" must be a list of entity IDs`);
    }
  }

  connectedCallback(): void {
    super.connectedCallback();
    this.subscribe();
    void loadHaMap().then((ready) => {
      this.mapReady = ready;
      this.requestUpdate();
    });
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    this.unsubscribe();
    this.fitted = undefined;
  }

  protected configChanged() {
    this.subscribe();
  }

  protected stateChanged() {
    this.subscribe();
  }

  /** Follow `trek/trip_map/subscribe` of the selected account's entry. */
  private subscribe() {
    const entryId = this.isConnected ? this.account?.entryId : undefined;
    const connection = this.hass?.connection;
    if (this.subscription && entryId === this.entryId) return;
    this.unsubscribe();
    if (!entryId || !connection) return;
    if (entryId !== this.entryId) {
      this.data = undefined;
      this.selected = undefined;
    }
    this.entryId = entryId;
    this.failed = false;
    const request = ++this.request;
    const subscription = connection.subscribeMessage<unknown>(
      (message) => {
        if (request !== this.request) return;
        this.data = parseTripMap(message);
        this.failed = false;
        this.requestUpdate();
      },
      { type: SUBSCRIBE_TYPE, entry_id: entryId },
    );
    this.subscription = subscription;
    subscription.catch(() => {
      if (request !== this.request) return;
      this.failed = true;
      this.requestUpdate();
    });
  }

  private unsubscribe() {
    this.request += 1;
    const subscription = this.subscription;
    this.subscription = undefined;
    void subscription
      ?.then((unsubscribe) => unsubscribe())
      .catch(() => undefined);
  }

  protected defaultTitle() {
    return this.strings.mapTitle;
  }

  protected icon() {
    return "mdi:map-legend";
  }

  getCardSize(): number {
    return 8;
  }

  private draw(data: TripMap): Drawn {
    const showIdeas = this.config?.show_ideas === true;
    const showTransport = this.config?.show_transport !== false;
    const strings = this.strings;
    const drawn = this.drawn;
    if (
      drawn &&
      drawn.data === data &&
      drawn.showIdeas === showIdeas &&
      drawn.showTransport === showTransport &&
      drawn.strings === strings
    ) {
      return drawn;
    }
    const layers = mapLayers(data, { showIdeas, showTransport });
    const fitted = new Set(layers.bounds.map((point) => point.join()));
    this.drawn = {
      data,
      showIdeas,
      showTransport,
      strings,
      layers,
      locations: layers.markers.map((marker) => {
        const element = markerElement(marker);
        const size = Number.parseInt(element.style.width, 10);
        return {
          id: marker.id,
          location: [marker.lat, marker.lng],
          element,
          elementSize: [size, size],
          title: this.markerTitle(marker),
          activatable: true,
          fit: fitted.has(`${marker.lat},${marker.lng}`),
        };
      }),
      paths: layers.lines.map((line) => ({
        name: lineName(strings, line),
        color: line.color,
        points: line.points.map((point) => ({
          point: [point.lat, point.lng],
          timestamp: timestamp(point),
        })),
      })),
    };
    return this.drawn;
  }

  private markerTitle(marker: MapMarker): string {
    const s = this.strings;
    if (marker.kind === "place") {
      return `${s.day(marker.day!.day_number)}, ${marker.label}. ${marker.name}`;
    }
    if (marker.kind === "stay") return `${s.stay}: ${marker.name}`;
    if (marker.kind === "idea") return `${s.idea}: ${marker.name}`;
    return `${marker.transport!.title}: ${marker.name}`;
  }

  private select(event: CustomEvent<{ id: string }>) {
    this.selected = event.detail.id;
    this.requestUpdate();
  }

  private close() {
    if (this.selected === undefined) return;
    this.selected = undefined;
    this.requestUpdate();
  }

  protected updated() {
    const map = this.renderRoot.querySelector<HaMapElement>("ha-map");
    const bounds = this.drawn?.layers.bounds;
    if (!map || !bounds?.length || typeof map.fitBounds !== "function") return;
    const key = JSON.stringify(bounds);
    if (this.fitted?.key === key && this.fitted.map === map) return;
    this.fitted = { key, map };
    map.fitBounds(bounds, { zoom: MAX_ZOOM, pad: 0.1 });
  }

  protected renderBody(hass: HomeAssistant, _account: TrekAccount) {
    const s = this.strings;
    if (this.failed) {
      return this.message(s.mapError, "mdi:alert-circle-outline", true);
    }
    if (this.mapReady === false) {
      return this.message(s.mapUnavailable, "mdi:map-marker-off", true);
    }
    const data = this.data;
    if (!data || this.mapReady === undefined) {
      return this.message(s.loading, "mdi:timer-sand");
    }
    if (data.status === "none" || !data.trip) {
      return this.message(s.noMapTrip, "mdi:map-marker-off");
    }
    const drawn = this.draw(data);
    const { layers } = drawn;
    const showTransport = this.config?.show_transport !== false;
    const summary = this.renderSummary(hass, data);
    if (!layers.markers.length && !layers.lines.length) {
      return html`${summary}
      ${this.message(s.noMapPlaces, "mdi:map-marker-question-outline")}`;
    }
    const theme = (this.config?.theme_mode as string | undefined) ?? "auto";
    return html`${summary}
      <div class="map" @keydown=${this.onKeydown}>
        <ha-map
          .entities=${this.config?.entities as string[] | undefined}
          .paths=${drawn.paths}
          .editableLocations=${drawn.locations}
          .themeMode=${theme}
          @editable-location-clicked=${this.select}
        ></ha-map>
        ${this.renderPopup(hass, data, layers)}
      </div>
      ${
        layers.days.length
          ? html`<ul class="legend small" aria-label=${s.mapLegend}>
              ${layers.days.map(
                (day) =>
                  html`<li
                    class=${day.today ? "today" : data.today !== null ? "faded" : ""}
                  >
                    <span
                      class="dot"
                      style="background: ${day.color}"
                      aria-hidden="true"
                    ></span
                    >${day.today ? `${s.day(day.day_number)} (${s.today})` : s.day(day.day_number)}
                  </li>`,
              )}
            </ul>`
          : nothing
      }
      ${
        showTransport && !data.transport_available
          ? html`<span class="muted small">${s.transportNeedsOAuth}</span>`
          : nothing
      }`;
  }

  private onKeydown(event: KeyboardEvent) {
    if (event.key === "Escape") this.close();
  }

  private renderSummary(hass: HomeAssistant, data: TripMap) {
    const s = this.strings;
    const trip = data.trip!;
    const current = data.status === "current";
    const detail =
      current && data.today !== null
        ? s.dayOf(data.today, data.days.length || data.today)
        : formatDateRange(hass, trip.start_date, trip.end_date);
    return html`<div class="summary">
      <span class="muted small">${current ? s.currentTrip : s.nextTrip}</span>
      <strong>${trip.title}</strong>
      ${detail ? html`<span class="muted small">${detail}</span>` : nothing}
    </div>`;
  }

  private renderPopup(hass: HomeAssistant, data: TripMap, layers: MapLayers) {
    const marker = layers.markers.find((m) => m.id === this.selected);
    if (!marker) return nothing;
    const s = this.strings;
    const lines: string[] = [];
    let address: string | null = null;
    let category: string | null = null;
    if (marker.place) {
      const place = marker.place;
      const day = marker.day!;
      const times = [
        formatClock(hass, place.time),
        formatClock(hass, place.end_time),
      ]
        .filter(Boolean)
        .join(" – ");
      lines.push(
        [s.day(day.day_number), formatDay(hass, day.date), times]
          .filter(Boolean)
          .join(" · "),
      );
      address = place.address;
      category = place.category;
    } else if (marker.stay) {
      const stay = marker.stay;
      lines.push(
        [s.stay, formatDateRange(hass, stay.start_date, stay.end_date)]
          .filter(Boolean)
          .join(" · "),
      );
      const checks = [
        stay.check_in &&
          `${s.types.check_in} ${formatClock(hass, stay.check_in)}`,
        stay.check_out &&
          `${s.types.check_out} ${formatClock(hass, stay.check_out)}`,
      ].filter(Boolean);
      if (checks.length) lines.push(checks.join(" · "));
      address = stay.address;
    } else if (marker.idea) {
      lines.push(s.idea);
      address = marker.idea.address;
      category = marker.idea.category;
    } else {
      const transport = marker.transport!;
      lines.push(
        `${s.types[transport.type] ?? s.types.other}: ${transport.title}`,
      );
      const when = [transport.start, transport.end]
        .map((value) =>
          value
            ? `${formatDate(hass, value, false)} ${formatTime(hass, value)}`.trim()
            : "",
        )
        .filter(Boolean)
        .join(" – ");
      if (when) lines.push(when);
    }
    if (category) lines.push(category);
    const url = safeUrl(data.trip?.url);
    return html`<div class="popup" role="dialog" aria-label=${marker.name}>
      <h3>${marker.name}</h3>
      ${lines.map((line) => html`<span class="muted small">${line}</span>`)}
      ${address ? html`<span class="small">${address}</span>` : nothing}
      ${
        url
          ? html`<a
              class="small"
              href=${url}
              target="_blank"
              rel="noopener noreferrer"
              >${s.openInTrek}</a
            >`
          : nothing
      }
      <button
        class="plain close"
        type="button"
        aria-label=${s.close}
        @click=${this.close}
      >
        <ha-icon icon="mdi:close" aria-hidden="true"></ha-icon>
      </button>
    </div>`;
  }
}
