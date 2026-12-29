import { readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import assert from "node:assert/strict";

const bundle = readFileSync(
  "../custom_components/trek/www/trek-cards.js",
  "utf8",
);
const size = gzipSync(bundle).length;
assert.ok(size < 60 * 1024, "Bundle must remain below 60 KiB gzip");
for (const element of [
  "trek-trip-card",
  "trek-bookings-card",
  "trek-stats-card",
  "trek-packing-card",
  "trek-map-card",
  "trek-card-editor",
  "ll-strategy-dashboard-trek",
]) {
  assert.ok(bundle.includes(element), `${element} missing`);
}
assert.ok(
  !/\b(?:fetch|XMLHttpRequest|localStorage|sessionStorage)\b/.test(bundle),
  "Cards read Home Assistant only through hass; no storage or own requests",
);
assert.ok(
  !/(?:from|import)\s*\(?\s*["'](?:https?:|lit)/.test(bundle),
  "No external runtime imports",
);
console.log(`Card bundle verified: ${size} bytes gzip`);
