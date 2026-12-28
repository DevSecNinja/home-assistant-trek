import { defineConfig } from "@playwright/test";

// Offline harness: the production bundle against a synthetic Home Assistant.
export default defineConfig({
  testDir: "tests/browser",
  fullyParallel: true,
  reporter: process.env.CI
    ? [["list"], ["junit", { outputFile: "playwright-results.xml" }]]
    : "list",
  use: {
    baseURL: "http://127.0.0.1:4174",
    headless: true,
    reducedMotion: "reduce",
    timezoneId: "Europe/Amsterdam",
  },
  projects: [
    { name: "phone-light", use: { viewport: { width: 390, height: 844 } } },
    { name: "phone-dark", use: { viewport: { width: 390, height: 844 } } },
    { name: "tablet-light", use: { viewport: { width: 1024, height: 768 } } },
    { name: "tablet-dark", use: { viewport: { width: 1024, height: 768 } } },
  ],
  webServer: {
    command: "npm run harness",
    url: "http://127.0.0.1:4174/tests/harness/",
    reuseExistingServer: false,
  },
});
