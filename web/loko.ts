// Only called from the user's submit handler. No server credentials or polling.
export type Leg = {
  train: string;
  start: string;
  station: string;
  departed?: boolean;
  title?: string;
  destinations?: string[];
  path?: { station: string; at: number }[];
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
  train_name?: string;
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

const calls: number[] = [];
async function lookup(path: string, body: object) {
  const now = Date.now();
  while (calls.length && now - calls[0] >= 1000) calls.shift();
  if (calls.length >= 4)
    throw Error("Please wait a second before another lookup.");
  calls.push(now);
  const response = await fetch("https://lokox.devh.in/api/v1/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    credentials: "omit",
    referrerPolicy: "no-referrer",
    redirect: "error",
    signal: AbortSignal.timeout(15000),
  });
  if (response.status === 429)
    throw Error("Too many requests. Wait a minute before trying again.");
  if (!response.ok)
    throw Error("The live service is unavailable. Try again later.");
  return response.json();
}

export type Candidate = Leg & { destination: string; name: string };
type RouteTrain = {
  number: string;
  name: string;
  cancelled?: boolean;
  runs_today?: boolean;
  from_stop?: { stn_code: string; dep_time: number; day_num: number };
  to_stop?: { stn_code: string };
};
export async function searchRoute(
  from: string,
  to: string,
  date: string,
): Promise<Candidate[]> {
  const data = await lookup("search/route", { from, to, date });
  if (
    !Array.isArray(data?.trains) ||
    data.from !== from ||
    data.to !== to ||
    data.date !== date
  )
    throw Error("Could not verify the station pair and departure date.");
  const midnight = Date.parse(date + "T00:00:00+05:30") / 1000;
  const seen = new Set<string>();
  return data.trains.flatMap((train: RouteTrain) => {
    const stop = train?.from_stop;
    if (
      !stop ||
      stop.stn_code !== from ||
      train.to_stop?.stn_code !== to ||
      train.cancelled ||
      train.runs_today === false ||
      typeof train.number !== "string" ||
      !/^\d{5}$/.test(train.number) ||
      !Number.isInteger(stop.dep_time) ||
      stop.dep_time < 0 ||
      stop.dep_time >= 1440 ||
      !Number.isInteger(stop.day_num) ||
      stop.day_num < 1 ||
      stop.day_num > 6
    )
      return [];
    if (seen.has(train.number)) return [];
    seen.add(train.number);
    const start = new Date(Date.parse(date) - (stop.day_num - 1) * 86400000)
      .toISOString()
      .slice(0, 10);
    return [
      {
        train: train.number,
        name: typeof train.name === "string" ? train.name : "",
        destination: to,
        start,
        station: from,
        scheduled: midnight + stop.dep_time * 60,
        expected: null,
        observed: null,
      },
    ];
  });
}

export async function trainStops(
  train: string,
  start: string,
  arrival: boolean,
): Promise<Leg[]> {
  const data: Run = await lookup("train/live/status", {
    train_number: train,
    date: start,
    provider: "wimt",
  });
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
  const all = data.days_schedule;
  const valid = (s: Stop) =>
    s?.stops === true && !s.cancelled && /^[A-Z]{1,5}$/.test(s.station_code);
  const stops = all.filter(valid);
  return stops.flatMap((stop) => {
    const station = stop.station_code;
    if (
      stops.filter((s) => s.station_code === station).length !== 1 ||
      (arrival ? data.source_station : data.destination_station) === station
    )
      return [];
    const scheduled = arrival ? stop.sch_arrival_tm : stop.sch_departure_tm;
    if (!Number.isSafeInteger(scheduled) || scheduled <= 0 || scheduled % 60)
      return [];
    const observed = data.lastUpdateIsoDate ?? null;
    const estimate = arrival
      ? stop.actual_arrival_tm
      : stop.actual_departure_tm;
    const expected =
      data.eta === true &&
      observed &&
      Number.isSafeInteger(estimate) &&
      estimate! > 0
        ? estimate!
        : null;
    const destinations = arrival
      ? undefined
      : [
          ...new Set(
            stops.slice(stops.indexOf(stop) + 1).map((s) => s.station_code),
          ),
        ];
    return [
      {
        train,
        start,
        station,
        scheduled,
        expected,
        departed: stop.departed === true,
        observed: expected === null ? null : observed,
        destinations,
        path: (arrival
          ? stops.slice(0, stops.indexOf(stop))
          : stops.slice(stops.indexOf(stop) + 1)
        )
          .map((s) => ({
            station: s.station_code,
            at: s.sch_arrival_tm || s.sch_departure_tm,
          }))
          .filter(
            (s) => Number.isSafeInteger(s.at) && s.at > 0 && s.at % 60 === 0,
          ),
        title:
          typeof data.train_name === "string" ? data.train_name : undefined,
      },
    ];
  });
}

export function connections(incoming: Leg[], outgoing: Leg[]): Leg[][] {
  const result: Leg[][] = [];
  for (const leg of incoming) {
    const next = outgoing.find((o) => o.station === leg.station);
    if (
      next &&
      next.scheduled > leg.scheduled &&
      next.scheduled - leg.scheduled <= 86400
    )
      result.push([leg, next]);
  }
  return result;
}

// Route points stay on the device unless explicitly requested for weather.
export function withoutPath(key: string, value: unknown) {
  return key === "path" ? undefined : value;
}
