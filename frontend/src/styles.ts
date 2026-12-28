import { css } from "lit";

/**
 * Shared card styles. Colours come from Home Assistant's theme variables, so
 * the cards follow light, dark and custom themes without their own palette.
 */
export const cardStyles = css`
  :host {
    display: block;
    --trek-accent: var(--primary-color, #03a9f4);
    --trek-accent-rgb: var(--rgb-primary-color, 3, 169, 244);
    --trek-muted: var(--secondary-text-color, #727272);
    --trek-divider: var(--divider-color, rgba(0, 0, 0, 0.12));
    --trek-gap: 12px;
  }
  ha-card {
    height: 100%;
    box-sizing: border-box;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: var(--trek-gap);
    color: var(--primary-text-color, #212121);
  }
  .header {
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 0;
    font-size: var(--ha-font-size-l, 1.25rem);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: 1.3;
  }
  .header ha-icon {
    color: var(--trek-accent);
    --mdc-icon-size: 22px;
  }
  .muted {
    color: var(--trek-muted);
  }
  .small {
    font-size: var(--ha-font-size-s, 0.875rem);
  }
  .message {
    display: flex;
    gap: 8px;
    align-items: flex-start;
    color: var(--trek-muted);
    margin: 0;
  }
  .message ha-icon {
    flex: none;
    --mdc-icon-size: 20px;
  }
  .message.warning ha-icon {
    color: var(--warning-color, #ffa600);
  }
  .bar {
    position: relative;
    height: 8px;
    border-radius: 4px;
    overflow: hidden;
    background: rgba(var(--trek-accent-rgb), 0.18);
  }
  .bar > span {
    position: absolute;
    inset: 0 auto 0 0;
    border-radius: inherit;
    background: var(--trek-accent);
  }
  .chip {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex: none;
    width: 36px;
    height: 36px;
    border-radius: 50%;
    color: var(--trek-accent);
    background: rgba(var(--trek-accent-rgb), 0.14);
    --mdc-icon-size: 20px;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
    white-space: nowrap;
  }
  .ellipsis {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    min-width: 0;
  }
  button.plain {
    font: inherit;
    color: inherit;
    background: none;
    border: 0;
    padding: 0;
    cursor: pointer;
    text-align: inherit;
  }
  button.plain:focus-visible {
    outline: 2px solid var(--trek-accent);
    outline-offset: 2px;
    border-radius: 8px;
  }
`;
