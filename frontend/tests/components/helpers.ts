import "../../src/index";
import type { TrekCardConfig } from "../../src/base";
import type { HomeAssistant } from "../../src/types";

type CardElement = HTMLElement & {
  hass?: HomeAssistant;
  setConfig(config: TrekCardConfig): void;
  updateComplete: Promise<boolean>;
};

export async function settle(element: HTMLElement) {
  for (let i = 0; i < 5; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 0));
    await (element as CardElement).updateComplete;
  }
}

export async function mount<T extends CardElement = CardElement>(
  tag: string,
  config: Partial<TrekCardConfig>,
  hass: HomeAssistant,
): Promise<T> {
  const element = document.createElement(tag) as T;
  element.setConfig({ type: `custom:${tag}`, ...config });
  element.hass = hass;
  document.body.append(element);
  await settle(element);
  return element;
}

export function text(element: HTMLElement): string {
  return (element.shadowRoot?.textContent ?? "").replace(/\s+/g, " ").trim();
}
