import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const NOW = new Date("2026-07-05T10:00:00+02:00");

async function open(
  page: Page,
  query: string,
  testInfo: { project: { name: string } },
) {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  await page.clock.setFixedTime(NOW);
  const theme = testInfo.project.name.endsWith("dark") ? "dark" : "light";
  await page.goto(`/tests/harness/?theme=${theme}&${query}`);
  await page.waitForFunction(
    () => (window as unknown as { __ready?: boolean }).__ready,
  );
  return errors;
}

test("renders all cards for an OAuth account without errors", async ({
  page,
}, testInfo) => {
  const errors = await open(page, "", testInfo);
  await expect(page.getByTestId("trip")).toContainText("Summer in Portugal");
  await expect(page.getByTestId("trip")).toContainText("Day 5 of 14");
  await expect(page.getByTestId("bookings")).toContainText("Lisbon to Porto");
  await expect(page.getByTestId("bookings")).toContainText("Casa do Rio");
  await expect(page.getByTestId("stats")).toContainText("148");
  await expect(page.getByTestId("packing")).toContainText("3 of 5 packed");
  await expect(page.getByTestId("packing")).toContainText("Power adapter");
  expect(errors).toEqual([]);
  const results = await new AxeBuilder({ page }).include("main").analyze();
  expect(results.violations).toEqual([]);
  await page.screenshot({
    path: testInfo.outputPath(`cards-${testInfo.project.name}.png`),
    fullPage: true,
  });
});

test("shows the API-key hint, a countdown and Dutch strings", async ({
  page,
}, testInfo) => {
  const errors = await open(page, "accounts=apikey&lang=nl", testInfo);
  await expect(page.getByTestId("trip")).toContainText("Over 15 dagen");
  await expect(page.getByTestId("packing")).toContainText("OAuth");
  await expect(page.getByTestId("bookings")).toContainText("Geen boekingen");
  expect(errors).toEqual([]);
  const results = await new AxeBuilder({ page }).include("main").analyze();
  expect(results.violations).toEqual([]);
});

test("the editor picks an account and the card follows it", async ({
  page,
}, testInfo) => {
  await open(page, "accounts=oauth,apikey&cards=editor,trip", testInfo);
  await expect(page.getByTestId("trip")).toContainText(
    "Choose one in the card editor",
  );
  const changed = page.evaluate(
    () =>
      new Promise((resolve) =>
        document
          .querySelector("trek-card-editor")!
          .addEventListener("config-changed", (e) =>
            resolve((e as CustomEvent).detail.config),
          ),
      ),
  );
  await page.getByLabel("TREK account").selectOption({ label: "TREK demo" });
  expect(await changed).toEqual({
    type: "custom:trek-bookings-card",
    device: "dev-apikey",
  });
  const results = await new AxeBuilder({ page })
    .include("trek-card-editor")
    .analyze();
  expect(results.violations).toEqual([]);
});

test("cards fit narrow columns without horizontal overflow", async ({
  page,
}, testInfo) => {
  await open(page, "", testInfo);
  for (const id of ["trip", "bookings", "stats", "packing"]) {
    const overflow = await page
      .getByTestId(id)
      .evaluate((el) => el.scrollWidth - el.clientWidth);
    expect(overflow, id).toBeLessThanOrEqual(0);
  }
});
