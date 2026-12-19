import { test, expect } from "@playwright/test";

test("route, service day, live ranking and historical baseline", async ({
  page,
}, info) => {
  const day = new Date(Date.now() + 86400000 + 19800000)
    .toISOString()
    .slice(0, 10);
  const midnight = Date.parse(day + "T00:00:00+05:30") / 1000;
  const previous = new Date(Date.parse(day) - 86400000)
    .toISOString()
    .slice(0, 10);
  const calls: string[] = [];
  let cancelled = false;
  const route = (
    number: string,
    dep_time: number,
    from = "NDLS",
    to = "UMB",
    day_num = 1,
  ) => ({
    number,
    name: "Fixture express",
    runs_today: true,
    from_stop: { stn_code: from, dep_time, day_num },
    to_stop: { stn_code: to },
  });
  await page.route("https://lokox.devh.in/**", async (r) => {
    const req = r.request();
    const headers = {
      "access-control-allow-origin": "*",
      "access-control-allow-headers": "content-type",
    };
    if (req.method() === "OPTIONS") return r.fulfill({ headers, status: 204 });
    const { train_number, to, date, from } = req.postDataJSON();
    calls.push(train_number || to);
    if (req.url().endsWith("/search/route")) {
      return r.fulfill({
        headers,
        json: {
          date,
          from,
          to,
          trains: [
            route("12045", 1155),
            route("12345", 1190, "DLI"),
            route("33333", 1190, "NDLS", "CDG"),
            route("12260", 1185, "NDLS", "UMB", 2),
            route("12260", 1185, "NDLS", "UMB", 2),
            route("12560", 1205),
            { ...route("88888", 1188), cancelled: true },
          ],
        },
      });
    }
    const dep =
      train_number === "12260" ? 1185 : train_number === "12560" ? 1205 : 1155;
    if (train_number === "12260") expect(date).toBe(previous);
    await r.fulfill({
      headers,
      json: {
        train_number,
        start_date: date.split("-").reverse().join("-"),
        running_status: cancelled ? "cancelled" : "running",
        eta: true,
        lastUpdateIsoDate: new Date(Date.now() - 90000).toISOString(),
        days_schedule: [
          {
            station_code: "NDLS",
            stops: true,
            sch_arrival_tm: midnight + 1085 * 60,
            actual_arrival_tm: midnight + 1104 * 60,
            sch_departure_tm: midnight + dep * 60,
            actual_departure_tm: midnight + (dep === 1185 ? 1215 : dep) * 60,
          },
          { station_code: "UMB", stops: true },
          { station_code: "CDG", stops: true },
        ],
      },
    });
  });
  await page.goto("/#live");
  await page.getByLabel("Incoming train number").fill("11842");
  await page.getByLabel("Outgoing train number").fill("12045");
  for (const side of ["Incoming", "Outgoing"])
    await page.getByLabel(side + " start date").fill(day);
  await page.getByRole("button", { name: "Check live status" }).click();
  await page.getByLabel("Destination").selectOption("UMB");
  expect(calls).toHaveLength(2);
  await page.getByRole("button", { name: "Find later trains" }).click();
  const options = page.locator(".backupRow");
  await expect(options).toHaveCount(2);
  await expect(options.first()).toContainText("12260");
  await expect(options.first()).toContainText("14% historical");
  await expect(options.first()).toContainText("Unverified timetable");
  await expect(page.locator(".backup .best")).toHaveCount(0);
  await page.getByLabel("Check train 12260").click();
  await expect(options.last()).toContainText("+95 min");
  await expect(options.last()).toContainText("14% historical");
  await page.clock.setFixedTime(new Date(Date.now() + 3000));
  await page.getByLabel("Check train 12560").click();
  await expect(options.first()).toContainText(
    "Earliest qualifying live option",
  );
  await expect(options.first()).toContainText("+85 min");
  expect(calls).toEqual(["11842", "12045", "UMB", "12260", "12560"]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
  await page.screenshot({
    path: info.outputPath("options.png"),
    fullPage: true,
  });
  cancelled = true;
  await page.getByLabel("Check train 12560").click();
  await expect(options).toHaveCount(1);
  await expect(options.first()).toContainText(
    "Earliest qualifying live option",
  );
  await page.getByText("Use this train").click();
  await expect(page.getByLabel("Outgoing train number")).toHaveValue("12260");
  await page.getByText("Undo").click();
  await expect(page.getByLabel("Outgoing train number")).toHaveValue("12045");
  await page.getByLabel("Destination").selectOption("CDG");
  await expect(options).toHaveCount(0);
});
