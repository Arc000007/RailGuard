import { test, expect } from "@playwright/test";
test("plan a route, personalize a transfer and restore locally", async ({
  page,
}, info) => {
  const day = new Date(Date.now() + 86400000 + 19800000)
    .toISOString()
    .slice(0, 10);
  const midnight = Date.parse(day + "T00:00:00+05:30") / 1000;
  let requests = 0;
  await page.route("https://lokox.devh.in/**", async (route) => {
    const headers = {
      "access-control-allow-origin": "*",
      "access-control-allow-headers": "content-type",
    };
    if (route.request().method() === "OPTIONS")
      return route.fulfill({ headers, status: 204 });
    requests++;
    const { from, to, date, train_number } = route.request().postDataJSON();
    if (from)
      return route.fulfill({
        headers,
        json: {
          from,
          to,
          date,
          trains: [
            {
              number: from === "CSMT" ? "12345" : "54321",
              name: "Test Express",
              from_stop: { stn_code: from, dep_time: 600, day_num: 1 },
              to_stop: { stn_code: to },
            },
          ],
        },
      });
    const stop = (station_code: string, mins: number) => ({
      station_code,
      stops: true,
      sch_arrival_tm: midnight + mins * 60,
      sch_departure_tm: midnight + (mins + 45) * 60,
      actual_arrival_tm: midnight + mins * 60,
      actual_departure_tm: midnight + (mins + 45) * 60,
    });
    await route.fulfill({
      headers,
      json: {
        train_number,
        start_date: date.split("-").reverse().join("-"),
        eta: true,
        lastUpdateIsoDate: new Date(Date.now() - 120000).toISOString(),
        days_schedule: [
          stop("LNL", 600),
          stop("PUNE", 675),
          stop(train_number === "12345" ? "STR" : "SUR", 750),
        ],
      },
    });
  });
  await page.goto("/");
  await page.screenshot({ path: info.outputPath("plan.png"), fullPage: true });
  for (const [i, from, to] of [
    [0, "CSMT", "PUNE"],
    [1, "PUNE", "SUR"],
  ] as const) {
    await page.getByText("Find train", { exact: true }).nth(i).click();
    if (i === 1)
      await expect(page.getByLabel("From", { exact: true })).toHaveValue(
        "PUNE",
      );
    await page.getByLabel("From", { exact: true }).fill(from);
    await page.getByLabel("To", { exact: true }).fill(to);
    await page.getByLabel("Boarding date").fill(day);
    await page.getByText("Search route").click();
    await page.getByText(/Test Express/).click();
  }
  await page.getByText(/Transfer time ·/).click();
  await page.getByLabel("Walking (min)").fill("15");
  await page.getByText("Check live status").click();
  await expect(page.getByText("Change at PUNE")).toBeVisible();
  await expect(page.getByText(/22 min to spare/)).toBeVisible();
  await page.route("**/winter/forecast", async (route) => {
    const body = route.request().postDataJSON();
    expect(body.route.map((s: { station: string }) => s.station)).toEqual([
      "LNL",
      "PUNE",
      "SUR",
    ]);
    await route.fulfill({
      json: {
        fetched: Date.now() / 1000,
        stops: [
          {
            station: "PUNE",
            target: midnight + 675 * 60,
            forecast: {
              visibility: 120,
              weather_code: 45,
              at: midnight + 660 * 60,
              band: "Very low visibility",
            },
          },
        ],
      },
    });
  });
  await page.getByText("Check route forecast").click();
  await expect(page.getByText(/Very low visibility/)).toBeVisible();
  await expect(page.getByText(/22 min to spare/)).toBeVisible();
  if (process.env.RAILGUARD_TEST_WATCH === "1") {
    await page.getByText("Watch this transfer").click();
    await expect(page.getByText(/Last checked/)).toBeVisible();
    await page.getByText("Stop watch").click();
    await expect(page.getByText(/Last checked/)).toHaveCount(0);
  }
  await expect(page.getByText(/No validated estimate/)).toBeVisible();
  await page.getByRole("button", { name: /Suitcases/ }).click();
  await expect(page.getByText(/21 min to spare/)).toBeVisible();
  await page.getByLabel("Choose a shared stop").selectOption("0");
  await expect(page.getByText("Change at LNL")).toBeVisible();
  await page.getByText("Save journey").click();
  await expect(page.getByText("Remove", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Outgoing train number")).toHaveValue("54321");
  expect(requests).toBe(4);
  await page.getByText("Remove", { exact: true }).click();
  await page.reload();
  await expect(page.getByLabel("Outgoing train number")).toHaveValue("");
});
test("search offline by name, swap stations and personalize time", async ({
  page,
}, info) => {
  const external: string[] = [];
  page.on("request", (r) => {
    if (!r.url().startsWith("http://127.0.0.1:8765/")) external.push(r.url());
  });
  await page.goto("/");
  await page.getByText("Find train", { exact: true }).first().click();
  const from = page.getByRole("combobox", { name: "From" });
  const to = page.getByRole("combobox", { name: "To" });
  await from.fill("mumbai");
  await page.screenshot({
    path: info.outputPath("suggestions.png"),
    fullPage: true,
  });
  await page.getByRole("option", { name: /CSMT/ }).click();
  await to.fill("Pune");
  await to.press("ArrowDown");
  await to.press("Enter");
  await expect(to).toHaveValue("PUNE");
  await page.getByRole("button", { name: "Swap stations" }).click();
  await expect(from).toHaveValue("PUNE");
  await expect(to).toHaveValue("CSMT");
  await to.fill("PUNE");
  await to.press("Escape");
  await page.getByText("Search route").click();
  await expect(page.getByRole("alert")).toContainText("different");
  await page.getByRole("button", { name: "Back", exact: true }).click();
  await page.getByText(/Transfer time ·/).click();
  await page.getByRole("button", { name: /Suitcases/ }).click();
  await expect(page.getByLabel("Walking (min)")).toHaveValue("12");
  await page.getByRole("slider", { name: "Walking" }).fill("18");
  await expect(page.getByText(/Allow 30 minutes/)).toBeVisible();
  await page.screenshot({
    path: info.outputPath("budget.png"),
    fullPage: true,
  });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
  await page.getByText("Remember on this device").click();
  await page.reload();
  await page.getByText(/Transfer time · 30 min/).click();
  await page.getByText("Forget times").click();
  await page.reload();
  await expect(page.getByText(/Transfer time · 16 min/)).toBeVisible();
  expect(external).toEqual([]);
});
