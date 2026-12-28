import { defineConfig } from "@playwright/test";

// Live run against a real Home Assistant with the integration loaded. Started
// by `tests/e2e/run.sh cards-test`, which writes the connection details to
// TREK_CARDS_E2E_STATE. Not part of CI.
export default defineConfig({
  testDir: "tests/ha",
  workers: 1,
  timeout: 90_000,
  reporter: "list",
  use: {
    headless: true,
    reducedMotion: "reduce",
    timezoneId: "Europe/Amsterdam",
    viewport: { width: 1280, height: 900 },
  },
});
