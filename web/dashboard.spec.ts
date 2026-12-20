import { test, expect } from "@playwright/test";
test("journey, recommendations, edits and persistence", async ({
  page,
}, info) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  page.on("request", (r) => {
    if (!r.url().startsWith("http://127.0.0.1:8765/")) errors.push(r.url());
  });
  await page.goto("/#journey");
  await expect(page.getByText("6 minutes short")).toBeVisible();
  await expect(page.getByText("12%")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: info.outputPath("dashboard.png"),
    fullPage: true,
  });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
  await page.getByText("View later trains").click();
  await expect(page.locator(".option").first()).toContainText("11:30");
  await expect(page.locator(".option").first()).toContainText("+39 min");
  await page.getByText("Why this result?").click();
  await expect(page.getByText(/Simulated alerts/)).toContainText(
    "Tight → Likely to miss",
  );
  await page.getByRole("button", { name: /Recovery/ }).click();
  await expect(page.getByText("19 minutes to spare")).toBeVisible();
  await page.reload();
  await expect(page.getByText("19 minutes to spare")).toBeVisible();
  await page.getByRole("button", { name: "Edit transfer" }).click();
  await page.getByLabel("Walk (min)").fill("27");
  await page.getByText("Apply changes").click();
  await expect(page.getByText("No spare time")).toBeVisible();
  await page.getByRole("button", { name: "Edit transfer" }).click();
  await page.getByLabel("Arrival", { exact: true }).fill("11:20");
  await page.getByText("Apply changes").click();
  await expect(page.getByText("Custom times")).toBeVisible();
  await page.getByRole("button", { name: "Reset journey" }).click();
  await expect(page.getByText("29 minutes to spare")).toBeVisible();
  expect(errors).toEqual([]);
});
test("historical lookup abstains and restores", async ({ page }) => {
  await page.goto("/#journey");
  await page.getByText("Change pair").click();
  await page.getByLabel("Incoming train").fill("99999");
  await page.getByText("Check probability").click();
  await page.getByText("Use example").click();
  await expect(page.getByText("12%")).toBeVisible();
  await page.getByLabel("Help", { exact: true }).click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
test("automatic replay", async ({ page }) => {
  await page.goto("/#journey");
  await page.getByLabel("Reset journey").click();
  await page.getByLabel("Play replay").click();
  for (const expected of [
    "14 minutes to spare",
    "6 minutes short",
    "19 minutes to spare",
  ])
    await expect(page.getByText(expected)).toBeVisible({ timeout: 6500 });
});
test("invalid time allowance, no later options and replay pause", async ({
  page,
}) => {
  await page.goto("/#journey");
  await page.getByLabel("Play replay").click();
  await page.getByLabel("Pause replay").click();
  await expect(page.getByLabel("Resume replay")).toBeVisible();
  await page.getByRole("button", { name: "Edit transfer" }).click();
  const walk = page.getByLabel("Walk (min)");
  await walk.fill("-1");
  await page.getByText("Apply changes").click();
  await expect(walk).toBeVisible();
  await walk.fill("1440");
  await page.getByText("Apply changes").click();
  await expect(page.getByText(/No qualifying departure/)).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
});
test("personal transfer time in Pune", async ({ page }) => {
  await page.goto("/#history");
  await page.getByRole("combobox").selectOption("PUNE");
  await expect(page.getByText("22%")).toBeVisible();
  await page.getByRole("slider").fill("24");
  await expect(page.getByText("51%")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
});
test("guided example teaches the transfer without changing the saved pair", async ({
  page,
}) => {
  await page.goto("/#history");
  await page.getByRole("combobox").selectOption("MAS");
  await page.getByRole("link", { name: "Live check" }).click();
  await page.getByText("Try a sample journey").click();
  await expect(page.getByText("22%")).toBeVisible();
  await expect(page.getByText(/4 minutes to spare/)).toBeVisible();
  await page.getByRole("button", { name: /Suitcases/ }).click();
  await expect(page.getByText("51%")).toBeVisible();
  await expect(page.getByText(/4 minutes short/)).toBeVisible();
  await page.getByRole("slider").fill("20");
  await expect(page.getByText(/exactly enough/)).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
  await page.getByText("Explore other cities", { exact: false }).click();
  await expect(page.getByRole("combobox")).toHaveValue("MAS");
});
