import { withoutPath } from "./loko";
import { useEffect, useState } from "react";
import { CloudFog, ArrowRight, Bell, RotateCcw } from "lucide-react";
import { Leg } from "./loko";

async function post<T>(
  path: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body, withoutPath),
    signal,
  });
  if (!res.ok) throw Error();
  return res.json();
}
const clock = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
const human = (text: string) => text.toLowerCase().replaceAll("_", " ");
const margin = (m: number) =>
  m === 0
    ? "No spare time"
    : Math.abs(m) + (m < 0 ? " min short" : " min to spare");
const percent = (p: number) => Math.round(p * 100) + "%";
type Choice = {
  train: string;
  probability: number;
  margin: number;
  status: string;
};
type Simulation = {
  runtime?: string;
  current: Choice;
  options: Choice[];
  band: string;
};
const initial = { incoming: 60, outgoing: 0, minutes: 16, visibility: 150 };
export function Winter() {
  const [inputs, set] = useState(initial);
  const [answer, show] = useState<Simulation>();
  const [failed, fail] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    show(undefined);
    fail(false);
    const timer = setTimeout(
      () =>
        post<Simulation>("/winter/simulate", inputs, abort.signal)
          .then((r) => {
            if (!abort.signal.aborted) show(r);
          })
          .catch(() => {
            if (!abort.signal.aborted) fail(true);
          }),
      110,
    );
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [inputs]);
  return (
    <section className="explorer winter">
      <span className="kicker">
        <CloudFog /> Winter lab · Simulation only
      </span>
      <h1>Will the connection hold?</h1>
      <p>
        New Delhi · 11842 arrives at 18:05 and 12045 leaves at 19:15 IST. Try a
        late arrival, then see what happens if both trains slow down.
      </p>
      <div className="card">
        <div className="scenarios">
          {[
            ["On time", 0, 0, 3000],
            ["Fog & delay", 60, 0, 150],
            ["Recovery", 60, 25, 400],
          ].map(([name, a, b, v]) => (
            <button
              key={name}
              aria-pressed={
                inputs.incoming === a &&
                inputs.outgoing === b &&
                inputs.visibility === v
              }
              onClick={() =>
                set({
                  ...inputs,
                  incoming: Number(a),
                  outgoing: Number(b),
                  visibility: Number(v),
                })
              }
            >
              {name}
            </button>
          ))}
        </div>
        <div
          className={
            "winterBand " + (answer && answer.current.margin < 0 ? "short" : "")
          }
          aria-live="polite"
        >
          {answer ? (
            <>
              <span>
                {answer.band} · {human(answer.current.status)}
              </span>
              <h2>{margin(answer.current.margin)}</h2>
              <p>
                {70 + inputs.outgoing - inputs.incoming} min between trains −{" "}
                {inputs.minutes} min needed
              </p>
              <p>
                {answer.current.margin < 15
                  ? "Check later departures before changing your plans."
                  : "Keep this connection and confirm the platform."}
              </p>
            </>
          ) : failed ? (
            "Simulation unavailable. Reset to retry."
          ) : (
            "Checking transfer…"
          )}
        </div>
        {(
          [
            ["incoming", "Arrival delay", 0, 120],
            ["outgoing", "Departure delay", 0, 120],
            ["minutes", "Your transfer", 5, 90],
            ["visibility", "Visibility", 0, 5000],
          ] as const
        ).map(([key, label, min, max]) => (
          <label key={key}>
            <span className="between">
              {label}
              <b>
                {inputs[key]} {key === "visibility" ? "m" : "min"}
              </b>
            </span>
            <input
              aria-label={label}
              type="range"
              min={min}
              max={max}
              step={key === "visibility" ? 50 : 1}
              value={inputs[key]}
              onChange={(e) =>
                set({ ...inputs, [key]: Number(e.target.value) })
              }
            />
          </label>
        ))}
        <p>
          Visibility is a separate warning. It does not predict delays or change
          historical odds.
        </p>
        <button className="link" onClick={() => set({ ...initial })}>
          <RotateCcw /> Reset example
        </button>
      </div>
      {answer && (
        <div className="card">
          <small className="kicker">
            {answer.runtime ?? "Local calculation"}
          </small>
          <h2>What could I take instead?</h2>
          <p>
            Historical risk of having less than {inputs.minutes} min on the
            original pair is {percent(answer.current.probability)}.
          </p>
          {answer.options.map((o) => (
            <div className="weatherStop" key={o.train}>
              <strong>
                {o.train} · {o.train === "12260" ? "19:45" : "20:05"} IST
              </strong>
              <div>
                {margin(o.margin)} · {percent(o.probability)} historical
                shortfall
              </div>
            </div>
          ))}
          {!answer.options.length && (
            <p>
              No sample departure offers 15 spare minutes. Ask station staff
              about a later service.
            </p>
          )}
          <p>
            Illustrative schedules only. Check the route, running status and
            tickets before switching.
          </p>
        </div>
      )}
      <ForecastPanel
        route={[{ station: "NDLS", at: Math.floor(Date.now() / 60000) * 60 }]}
        intro="Separate from the simulation, check the current hour’s real forecast at New Delhi. Only the station coordinates go to Open-Meteo."
      />
      <a className="tryExample" href="#live">
        Check my trains <ArrowRight />
      </a>
    </section>
  );
}

type Forecast = {
  fetched: number | null;
  stops: {
    station: string;
    target: number;
    forecast: null | {
      at: number;
      visibility: number;
      weather_code: number;
      temperature_2m: number | null;
      relative_humidity_2m: number | null;
      dew_point_2m: number | null;
      precipitation: number | null;
      band: string;
    };
  }[];
};
export function Fog({
  legs,
  stale,
  destination,
}: {
  legs: Leg[];
  stale: boolean;
  destination: string;
}) {
  const [a, b] = legs;
  const before = a.path ?? [],
    after = b.path ?? [];
  const last = after.findIndex((s) => s.station === destination);
  const onward = last < 0 ? after : after.slice(0, last + 1);
  const route = [
    before[0],
    before[Math.floor(before.length / 2)],
    {
      station: a.station,
      at: stale ? a.scheduled : (a.expected ?? a.scheduled),
    },
    onward[Math.floor(onward.length / 2)],
    onward.at(-1),
  ].filter(
    (s, i, arr): s is { station: string; at: number } =>
      !!s && arr.findIndex((t) => t?.station === s.station) === i,
  );
  return (
    <ForecastPanel
      route={route}
      intro={`Sample the train route around ${a.station}. ${stale || !a.expected ? "Using timetable times." : "Using expected arrival and scheduled route times."} Only station coordinates go to Open-Meteo.`}
    />
  );
}
function ForecastPanel({
  route,
  intro,
}: {
  route: { station: string; at: number }[];
  intro: string;
}) {
  const [data, save] = useState<Forecast>();
  const [busy, wait] = useState(false);
  const [error, fail] = useState(false);
  const [now, tick] = useState(Date.now());
  useEffect(() => {
    const id = setInterval(() => tick(Date.now()), 30000);
    return () => clearInterval(id);
  }, []);
  async function load() {
    wait(true);
    fail(false);
    try {
      save(await post<Forecast>("/winter/forecast", { route }));
      tick(Date.now());
    } catch {
      fail(true);
    } finally {
      wait(false);
    }
  }
  const expired = data?.fetched && now / 1000 - data.fetched >= 900;
  return (
    <section className="weatherBox">
      <h2>
        <CloudFog /> Fog mode
      </h2>
      <p>{intro}</p>
      <button className="outline" disabled={busy} onClick={load}>
        {busy
          ? "Checking…"
          : data
            ? "Refresh forecast"
            : route.length === 1
              ? "Check station forecast"
              : "Check route forecast"}
      </button>
      {error && (
        <p role="alert">
          Forecast unavailable. Confirm conditions at the station.
        </p>
      )}
      {data && !error && (
        <>
          <p>
            {data.fetched
              ? "Forecast retrieved " + clock(data.fetched) + " IST"
              : "Forecast unavailable"}
            {expired ? " · Stale, refresh before use" : ""}
          </p>
          {data.stops.map(({ station, target, forecast: f }) => (
            <div className="weatherStop" key={station}>
              <strong>
                {station}· {clock(target)}
              </strong>
              {f && !expired ? (
                <>
                  <div className={f.visibility < 1000 ? "caution" : ""}>
                    {f.band} · {Math.round(f.visibility)} m{" "}
                    {[45, 48].includes(f.weather_code) ? " · Fog code" : ""}
                  </div>
                  <small>
                    Forecast {clock(f.at)} IST · {f.temperature_2m ?? "–"}°C ·
                    Humidity {f.relative_humidity_2m ?? "–"}% · Dew point{" "}
                    {f.dew_point_2m ?? "–"}°C · {f.precipitation ?? "–"} mm
                  </small>
                </>
              ) : (
                <div>No current forecast for this stop and time.</div>
              )}
            </div>
          ))}
          {!expired &&
            data.stops.some(
              (s) =>
                s.forecast &&
                (s.forecast.visibility < 1000 ||
                  [45, 48].includes(s.forecast.weather_code)),
            ) && (
              <p className="caution">
                Reduced visibility may affect this route. Check railway updates
                and keep a backup ready.
              </p>
            )}
          <p>
            Forecasts are not station observations. Below 1 km is flagged, below
            200 m is very low. Visibility alone cannot confirm fog or a delay.
            Historical risk stays separate.
          </p>
          <a
            className="link"
            href="https://open-meteo.com/"
            target="_blank"
            rel="noreferrer"
          >
            Weather data by Open-Meteo · CC BY 4.0
          </a>
        </>
      )}
    </section>
  );
}

type RecordView = {
  title?: string;
  until: number;
  checked: number;
  alerts: boolean;
  history: {
    at: number;
    status: string;
    margin: number | null;
    alert: string | null;
  }[];
  conflict?: boolean;
};
const storage = "railguard.local.watch";
export function Watch({
  payload,
}: {
  payload?: { legs: Leg[]; allowances: number[] };
}) {
  const [doc, set] = useState<RecordView>();
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const [alerts, enable] = useState(true);
  async function request(action: string) {
    try {
      let token = localStorage.getItem(storage);
      if (!token && action !== "save") return;
      if (!token) {
        token =
          crypto.randomUUID().replaceAll("-", "") +
          crypto.randomUUID().replaceAll("-", "");
        localStorage.setItem(storage, token);
      }
      wait(true);
      fail("");
      const result = await post<RecordView>("/watch", {
        action: action === "poll" ? "read" : action,
        token,
        payload: action === "save" ? payload : undefined,
        alerts,
      });
      if (result.conflict) {
        fail(
          "Another journey is being watched. Stop it first or refresh this view.",
        );
        return;
      }
      if (action === "cancel") localStorage.removeItem(storage);
      if (result.title && action !== "poll") enable(result.alerts);
      set(result);
    } catch {
      fail(
        "Could not update this watch. Check local MongoDB and refresh your train reports.",
      );
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    request("read");
    const timer = setInterval(() => {
      if (
        document.visibilityState === "visible" &&
        localStorage.getItem(storage)
      )
        request("poll");
    }, 60000);
    return () => clearInterval(timer);
  }, []);
  if (!payload && !doc?.title && !error) return null;
  return (
    <section className="weatherBox">
      <h2>
        <Bell /> Journey watch
      </h2>
      <p>
        One journey on this device. The local server checks report age every
        minute for up to 24 hours. Refresh train times manually. Alerts appear
        here only.
      </p>
      {doc?.title && (
        <>
          <strong>{doc.title}</strong>
          <p>
            Last checked {clock(doc.checked)} · Ends {clock(doc.until)} IST
          </p>
          {doc.history
            .slice(-5)
            .reverse()
            .map((r, i) => (
              <div key={i} className="weatherStop">
                {clock(r.at)} · {human(r.status)}{" "}
                {r.margin === null
                  ? " · Refresh train times"
                  : " · " + margin(r.margin)}
                {r.alert && <b> · Alert {human(r.alert)}</b>}
              </div>
            ))}
        </>
      )}
      {payload && (
        <>
          <label className="watchToggle">
            <input
              type="checkbox"
              checked={alerts}
              onChange={(e) => enable(e.target.checked)}
            />{" "}
            Record status alerts
          </label>
          <button
            className="outline"
            disabled={busy}
            onClick={() => request("save")}
          >
            {doc?.title ? "Update watch" : "Watch this transfer"}
          </button>
        </>
      )}
      {doc?.title && (
        <div className="between">
          <button
            className="link"
            disabled={busy}
            onClick={() => request("read")}
          >
            Refresh history
          </button>
          <button
            className="link"
            disabled={busy}
            onClick={() => request("cancel")}
          >
            Stop watch
          </button>
        </div>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
