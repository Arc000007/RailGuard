import { test, expect } from "@playwright/test";
test("fog remains separate from margin and recovery", async ({
  page,
}, info) => {
  await page.goto("/");
  await page.getByText("Try winter delays").click();
  await expect(page.getByText("6 min short", { exact: true })).toBeVisible();
  await expect(page.getByText(/Very low visibility/)).toBeVisible();
  await page.screenshot({
    path: info.outputPath("winter.png"),
    fullPage: true,
  });
  await page.getByRole("slider", { name: "Visibility" }).fill("4000");
  await expect(page.getByText(/No visibility flag/)).toBeVisible();
  await expect(page.getByText("6 min short", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Recovery" }).click();
  await expect(
    page.getByText("19 min to spare", { exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
});
