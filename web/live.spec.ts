import { test, expect } from "@playwright/test";

// Provider traffic is always intercepted. Use the next full IST day for the
// schedule so the local server's departure guard also works around midnight.
test("live checks are opt-in, preserve the timetable baseline and fail closed", async ({
  page,
}, info) => {
  const tomorrow = new Date(Date.now() + 86400000 + 19800000)
    .toISOString()
    .slice(0, 10);
  const start = Date.parse(tomorrow + "T00:00:00+05:30") / 1000;
  let mode = "fresh",
    requests = 0;
  await page.route("https://lokox.devh.in/**", async (route) => {
    const request = route.request();
    const headers = {
      "access-control-allow-origin": "*",
      "access-control-allow-headers": "content-type",
    };
    if (request.method() === "OPTIONS")
      return route.fulfill({ headers, status: 204 });
    requests++;
    const { train_number, date } = request.postDataJSON();
    const incoming = train_number === "11842";
    if (mode === "outage") return route.fulfill({ status: 429, headers });
    await route.fulfill({
      headers,
      json: {
        start_date: date.split("-").reverse().join("-"),
        running_status: mode === "cancelled" ? "cancelled" : "running",
        eta: incoming || mode !== "timetable",
        lastUpdateIsoDate: new Date(
          Date.now() - (mode === "stale" ? 1900000 : 60000),
        ).toISOString(),
        days_schedule: [
          {
            station_code: "NDLS",
            stops: true,
            sch_arrival_tm: start + 1085 * 60,
            sch_departure_tm: start + 1155 * 60,
            actual_arrival_tm: start + (mode === "late" ? 1150 : 1104) * 60,
            actual_departure_tm: start + 1155 * 60,
          },
        ],
      },
    });
  });
  await page.goto("/");
  await page.getByLabel("Incoming train number").fill("11842");
  await page.getByLabel("Outgoing train number").fill("12045");
  await page.getByText("Live check", { exact: true }).click();
  await page.getByLabel("Incoming start date").fill(tomorrow);
  await page.getByLabel("Outgoing start date").fill(tomorrow);
  expect(requests).toBe(0);
  await page.getByRole("button", { name: "Check live status" }).click();
  await expect(page.getByText(/35 min to spare/)).toBeVisible();
  await expect(page.getByText("33%")).toBeVisible();
  expect(requests).toBe(2);
  await page.screenshot({ path: info.outputPath("live.png"), fullPage: true });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
  for (const [scenario, message] of [
    ["late", "11 min short"],
    ["stale", "30 minutes old"],
    ["timetable", "Timetable only"],
    ["cancelled", "not confirmed running"],
    ["outage", "Too many requests"],
  ]) {
    mode = scenario;
    await page.clock.setFixedTime(new Date(Date.now() + requests * 3000));
    await page.getByRole("button", { name: "Check again" }).click();
    await expect(page.getByText(message, { exact: false })).toBeVisible();
    if (mode === "late") await expect(page.getByText("33%")).toBeVisible();
    else await expect(page.locator(".verdict")).toHaveCount(0);
  }
});
