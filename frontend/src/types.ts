/** The subset of Home Assistant's frontend `hass` object the cards use. */
export interface HassEntity {
  entity_id: string;
  state: string;
  attributes: Record<string, unknown>;
  last_changed?: string;
  last_updated?: string;
}

/** `hass.entities`: the display registry the frontend keeps in memory. */
export interface EntityDisplayEntry {
  entity_id: string;
  device_id?: string | null;
  platform?: string;
  translation_key?: string;
}

export interface DeviceEntry {
  id: string;
  name?: string | null;
  name_by_user?: string | null;
  config_entries?: string[];
}

/** `hass.connection`: the websocket connection of the frontend. */
export interface Connection {
  subscribeMessage<T>(
    callback: (message: T) => void,
    message: Record<string, unknown>,
  ): Promise<() => Promise<void> | void>;
}

export interface HomeAssistant {
  states: Record<string, HassEntity | undefined>;
  entities?: Record<string, EntityDisplayEntry | undefined>;
  devices?: Record<string, DeviceEntry | undefined>;
  language?: string;
  locale?: {
    language?: string;
    number_format?: string;
    time_format?: string;
    time_zone?: string;
  };
  config: { time_zone: string };
  connection?: Connection;
  callWS<T>(message: Record<string, unknown>): Promise<T>;
  callApi<T>(method: "GET", path: string): Promise<T>;
}

export interface LovelaceCardConfig {
  type: string;
  [key: string]: unknown;
}

/** One item of the `todo/item/list` websocket response. */
export interface TodoItem {
  uid: string;
  summary: string;
  status: "needs_action" | "completed";
  due?: string | null;
  description?: string | null;
}

/** One event of the `GET /api/calendars/<entity_id>` response. */
export interface CalendarEvent {
  summary: string;
  start: { dateTime?: string; date?: string } | string;
  end: { dateTime?: string; date?: string } | string;
  description?: string | null;
  location?: string | null;
  uid?: string | null;
}
