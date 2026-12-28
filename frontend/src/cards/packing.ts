import { css, html, nothing } from "lit";
import { assertInteger, TrekCard, type TrekCardConfig } from "../base";
import { formatDate } from "../format";
import { openItems, packingView, withItems, type ListProgress } from "../model";
import type { TrekAccount } from "../registry";
import { cardStyles } from "../styles";
import type { HomeAssistant, TodoItem } from "../types";

export const DEFAULT_OPEN_ITEMS = 5;
const REFRESH_MS = 15 * 60_000;
type ListKey = "packing" | "todos";

/** Packing and to-do progress of the focus trip, with the open items. */
export class TrekPackingCard extends TrekCard {
  static styles = [
    cardStyles,
    css`
      section {
        display: flex;
        flex-direction: column;
        gap: 8px;
      }
      section + section {
        padding-top: var(--trek-gap);
        border-top: 1px solid var(--trek-divider);
      }
      .row {
        display: flex;
        align-items: center;
        gap: 12px;
      }
      .row .text {
        display: flex;
        flex-direction: column;
        flex: 1;
        min-width: 0;
      }
      h3 {
        margin: 0;
        font-size: var(--ha-font-size-m, 1rem);
        font-weight: var(--ha-font-weight-medium, 500);
      }
      .percent {
        font-size: var(--ha-font-size-l, 1.25rem);
        font-weight: var(--ha-font-weight-bold, 600);
        font-variant-numeric: tabular-nums;
      }
      li {
        display: flex;
        align-items: baseline;
        gap: 8px;
        padding: 2px 0;
      }
      li ha-icon {
        --mdc-icon-size: 16px;
        color: var(--trek-muted);
        align-self: center;
      }
      li .due {
        margin-inline-start: auto;
        flex: none;
      }
    `,
  ];

  private items: Partial<Record<ListKey, TodoItem[]>> = {};
  private failed = false;
  private timer?: ReturnType<typeof setInterval>;
  private request = 0;

  static getStubConfig(hass?: HomeAssistant): TrekCardConfig {
    return TrekCard.stubConfig("custom:trek-packing-card", hass);
  }

  protected validate(config: TrekCardConfig) {
    assertInteger(config, "max_items", 1, 50);
  }

  connectedCallback(): void {
    super.connectedCallback();
    this.timer = setInterval(() => void this.load(), REFRESH_MS);
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    clearInterval(this.timer);
  }

  private get maxItems() {
    return this.config?.max_items ?? DEFAULT_OPEN_ITEMS;
  }

  protected configChanged() {
    this.items = {};
    void this.load();
  }

  protected stateChanged(previous: HomeAssistant | undefined) {
    const account = this.account;
    if (!previous || !account) return;
    const keys = [
      "packing",
      "todos",
      "packing_progress",
      "open_todos",
    ] as const;
    if (
      keys.some((key) => {
        const id = account.entities[key];
        return id && previous.states[id] !== this.hass?.states[id];
      })
    ) {
      void this.load();
    }
  }

  /** Read both to-do lists through the `todo/item/list` websocket command. */
  async load(): Promise<void> {
    const hass = this.hass;
    const account = this.account;
    if (!hass || !account) return;
    const request = ++this.request;
    const lists = (["packing", "todos"] as const).filter(
      (key) => account.entities[key],
    );
    const results = await Promise.allSettled(
      lists.map((key) =>
        hass.callWS<{ items: TodoItem[] }>({
          type: "todo/item/list",
          entity_id: account.entities[key],
        }),
      ),
    );
    if (request !== this.request) return;
    const items: Partial<Record<ListKey, TodoItem[]>> = {};
    this.failed = false;
    results.forEach((result, index) => {
      if (result.status === "fulfilled")
        items[lists[index]!] = result.value.items;
      else this.failed = true;
    });
    this.items = items;
    this.requestUpdate();
  }

  protected defaultTitle() {
    return this.strings.packingTitle;
  }

  protected icon() {
    return "mdi:bag-checked";
  }

  getCardSize(): number {
    return 5;
  }

  protected renderBody(hass: HomeAssistant, account: TrekAccount) {
    const s = this.strings;
    const view = packingView(hass, account);
    if (view.unsupported) return this.message(s.needsOAuth, "mdi:lock-outline");
    const packing = withItems(view.packing, this.items.packing);
    const todos = withItems(view.todos, this.items.todos);
    return html`
      ${this.renderList(hass, "packing", packing)}
      ${this.renderList(hass, "todos", todos)}
      ${
        this.failed
          ? this.message(s.itemsError, "mdi:alert-circle-outline", true)
          : nothing
      }
    `;
  }

  private renderList(
    hass: HomeAssistant,
    key: ListKey,
    progress: ListProgress,
  ) {
    const s = this.strings;
    if (
      !progress.entityId &&
      progress.total === undefined &&
      progress.open === undefined
    ) {
      return nothing;
    }
    const isPacking = key === "packing";
    const title = isPacking ? s.packing : s.todos;
    const hasTotal =
      progress.total !== undefined && progress.done !== undefined;
    const percent =
      hasTotal && progress.total
        ? Math.round((progress.done! / progress.total) * 100)
        : 0;
    const summary = hasTotal
      ? (isPacking ? s.packedOf : s.doneOf)(progress.done!, progress.total!)
      : progress.open !== undefined
        ? s.openCount(progress.open)
        : "";
    const open = openItems(this.items[key]);
    const shown = open.slice(0, this.maxItems);
    const allDone = this.items[key] !== undefined && !open.length;
    return html`<section aria-label=${title}>
      <div class="row">
        <span class="chip"
          ><ha-icon
            .icon=${isPacking ? "mdi:bag-suitcase" : "mdi:checkbox-marked-circle-outline"}
            aria-hidden="true"
          ></ha-icon
        ></span>
        <span class="text">
          <h3>${title}</h3>
          <span class="muted small">${summary}</span>
        </span>
        ${hasTotal ? html`<span class="percent">${percent}%</span>` : nothing}
      </div>
      ${
        hasTotal
          ? html`<div
              class="bar"
              role="progressbar"
              aria-label=${title}
              aria-valuemin="0"
              aria-valuemax="100"
              aria-valuenow=${percent}
              aria-valuetext=${summary}
            >
              <span style="width: ${percent}%"></span>
            </div>`
          : nothing
      }
      ${
        allDone
          ? html`<span class="muted small"
              >${isPacking ? s.allPacked : s.allDone}</span
            >`
          : nothing
      }
      ${
        shown.length
          ? html`<ul aria-label=${isPacking ? s.toPack : s.openTodos}>
              ${shown.map(
                (item) =>
                  html`<li>
                    <ha-icon
                      icon="mdi:checkbox-blank-outline"
                      aria-hidden="true"
                    ></ha-icon>
                    <span class="ellipsis">${item.summary}</span>
                    ${
                      item.due
                        ? html`<span class="due muted small"
                            >${s.due} ${formatDate(hass, item.due, false)}</span
                          >`
                        : nothing
                    }
                  </li>`,
              )}
            </ul>`
          : nothing
      }
      ${
        open.length > shown.length
          ? html`<span class="muted small"
              >${s.more(open.length - shown.length)}</span
            >`
          : nothing
      }
    </section>`;
  }
}
