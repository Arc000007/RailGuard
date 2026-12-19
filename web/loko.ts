// Only called from the user's submit handler. No server credentials or polling.
export type Leg = {
  train: string;
  start: string;
  station: "NDLS";
  scheduled: number;
  expected: number | null;
  observed: string | null;
};

type Stop = {
  station_code: string;
  stops: boolean;
  cancelled?: boolean;
  departed?: boolean;
  sch_arrival_tm: number;
  sch_departure_tm: number;
  actual_arrival_tm?: number;
  actual_departure_tm?: number;
};
type Run = {
  train_number?: string;
  start_date: string;
  days_schedule: Stop[];
  running_status?: string;
  lastUpdateIsoDate?: string;
  eta?: boolean;
  cancelled?: boolean;
  source_station?: string;
  destination_station?: string;
};

export async function trainStatus(
  train: string,
  start: string,
  arrival: boolean,
): Promise<Leg> {
  const response = await fetch(
    "https://lokox.devh.in/api/v1/train/live/status",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        train_number: train,
        date: start,
        provider: "wimt",
      }),
      credentials: "omit",
      referrerPolicy: "no-referrer",
      redirect: "error",
      signal: AbortSignal.timeout(15000),
    },
  );
  if (response.status === 429)
    throw Error("Too many requests. Wait a minute before trying again.");
  if (!response.ok)
    throw Error("The live service is unavailable. Try again later.");
  const data: Run = await response.json();
  if (
    !data ||
    data.start_date !== start.split("-").reverse().join("-") ||
    (data.train_number != null && String(data.train_number) !== train) ||
    !Array.isArray(data.days_schedule)
  )
    throw Error("Could not verify train " + train + " for that start date.");
  if (
    data.cancelled ||
    (data.running_status &&
      !["running", "not started", "not_started"].includes(
        data.running_status.toLowerCase(),
      ))
  )
    throw Error(
      "Train " +
        train +
        " is not confirmed running. Check station information.",
    );
  const stops = data.days_schedule.filter(
    (s) => s.station_code === "NDLS" && s.stops === true,
  );
  if (
    stops.length !== 1 ||
    stops[0].cancelled ||
    (arrival ? data.source_station : data.destination_station) === "NDLS"
  )
    throw Error(
      "No unique usable New Delhi stop for " +
        train +
        ". Check the route and direction.",
    );
  const stop = stops[0];
  if (!arrival && stop.departed)
    throw Error("Train " + train + " has already left New Delhi.");
  const observed = data.lastUpdateIsoDate ?? null;
  const scheduled = arrival ? stop.sch_arrival_tm : stop.sch_departure_tm;
  const estimate = arrival ? stop.actual_arrival_tm : stop.actual_departure_tm;
  const expected =
    data.eta === true && observed && Number.isSafeInteger(estimate)
      ? estimate!
      : null;
  return {
    train,
    start,
    station: "NDLS",
    scheduled,
    expected,
    observed: expected === null ? null : observed,
  };
}
