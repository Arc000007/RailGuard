import { withoutPath } from "./loko";
import { Fog, Watch } from "./winter";
import { useEffect, useRef, useState, FormEvent } from "react";
import {
  TrainFront,
  Search,
  ArrowRight,
  ArrowLeft,
  Bookmark,
  Check,
  Clock3,
  CloudFog,
  SlidersHorizontal,
  Radio,
  RefreshCw,
  ChartNoAxesCombined,
} from "lucide-react";
import { Alternatives } from "./alternatives";
import { Finder } from "./finder";
import { Leg, connections, trainStops } from "./loko";

const ist = "Asia/Kolkata";
const today = () =>
  new Intl.DateTimeFormat("en-CA", {
    timeZone: ist,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
const clock = (seconds: number) =>
  new Intl.DateTimeFormat("en-GB", {
    timeZone: ist,
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(seconds * 1000);
type Plan = {
  numbers: string[];
  dates: string[];
  allowances: number[];
  station: string;
  destination: string;
};
const storage = "railguard.saved.v1";
function savedPlan(): Plan | null {
  try {
    const plan = JSON.parse(localStorage.getItem(storage) || "null");
    if (
      plan &&
      [plan.numbers, plan.dates].every(
        (v) =>
          Array.isArray(v) &&
          v.length === 2 &&
          v.every((x) => typeof x === "string"),
      ) &&
      validTimes(plan.allowances) &&
      typeof plan.station === "string" &&
      typeof plan.destination === "string"
    )
      return plan;
  } catch {}
  return null;
}
const timeKey = "railguard.transfer.v1";
function validTimes(times: unknown): times is number[] {
  return (
    Array.isArray(times) &&
    times.length === 3 &&
    times.every((v) => Number.isInteger(v) && v >= 0 && v <= 1440)
  );
}
function storedTimes() {
  try {
    const values = JSON.parse(localStorage.getItem(timeKey) || "null");
    if (validTimes(values)) return values;
  } catch {}
  return null;
}
function blank(): Plan {
  return {
    numbers: ["", ""],
    dates: [today(), today()],
    allowances: storedTimes() ?? [8, 5, 3],
    station: "",
    destination: "",
  };
}
type Assessment = {
  status: string;
  usableMin: number | null;
  freshness: string;
  ages: (number | null)[];
  historical: {
    shortfallProbability: number | null;
    requiredMin?: number;
    pairedObservations?: number;
  };
};
const waiting: Record<string, string> = {
  past: "The departure has passed. Look for a later train below.",
  missing: "A live estimate or observation time is missing.",
  stale: "An update is at least 30 minutes old.",
};
const status: Record<string, string> = {
  LIKELY_TO_MISS: "Likely to miss",
  TIGHT: "Tight",
  WATCH: "Watch",
  COMFORTABLE: "Comfortable",
};
async function assess(legs: Leg[], allowances: number[]): Promise<Assessment> {
  const res = await fetch("/live/assessment", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ legs, allowances }, withoutPath),
  });
  if (!res.ok)
    throw Error(
      "Check both start dates and the transfer times. The scheduled departure must be within 24 hours after arrival.",
    );
  return res.json();
}
type Snapshot = {
  allowances: number[];
  pairs: Leg[][];
  index: number;
  result: Assessment;
};
export function Live() {
  const [preferred, setPreferred] = useState(storedTimes);
  const [saved, save] = useState(savedPlan);
  const [plan, setPlan] = useState<Plan>(() => saved ?? blank());
  const [finder, find] = useState<number | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [undo, setUndo] = useState<{ plan: Plan; snapshot: Snapshot }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [edited, edit] = useState(false);
  const [storageError, setStorageError] = useState(false);
  const next = useRef(0);
  const report = useRef<HTMLElement>(null);
  const legs = snapshot?.pairs[snapshot.index];
  const result = snapshot?.result;
  const score = result?.historical.shortfallProbability;
  const inactive = !!error || busy || edited || !validTimes(plan.allowances);
  const adjusting = !!snapshot && snapshot.allowances !== plan.allowances;
  const previous = inactive || adjusting;
  function adjust(allowances: number[]) {
    setPlan({ ...plan, allowances });
    setUndo(undefined);
  }
  function storeTimes(times: number[] | null) {
    try {
      if (times) localStorage.setItem(timeKey, JSON.stringify(times));
      else localStorage.removeItem(timeKey);
      setPreferred(times);
      setStorageError(false);
    } catch {
      setStorageError(true);
    }
  }
  const required = plan.allowances.reduce((a, b) => a + b, 0);
  const isSaved = JSON.stringify(plan) === JSON.stringify(saved);
  function forget() {
    try {
      localStorage.removeItem(storage);
      save(null);
      setStorageError(false);
    } catch {
      setStorageError(true);
    }
  }
  function remember() {
    try {
      if (isSaved) {
        localStorage.removeItem(storage);
        save(null);
      } else {
        localStorage.setItem(storage, JSON.stringify(plan));
        save(plan);
      }
      setStorageError(false);
    } catch {
      setStorageError(true);
    }
  }
  // Recheck observation age locally, never poll the external API.
  useEffect(() => {
    if (!legs || inactive) return;
    let current = true;
    async function age() {
      try {
        const updated = await assess(legs!, plan.allowances);
        if (current)
          setSnapshot((s) =>
            s && s.pairs[s.index] === legs
              ? { ...s, result: updated, allowances: plan.allowances }
              : s,
          );
      } catch {
        if (current)
          setError(
            "Cannot verify the age of the previous report. Check again.",
          );
      }
    }
    const pending = adjusting ? setTimeout(age, 180) : undefined;
    const timer = setInterval(age, 30000);
    document.addEventListener("visibilitychange", age);
    return () => {
      current = false;
      clearTimeout(pending);
      clearInterval(timer);
      document.removeEventListener("visibilitychange", age);
    };
  }, [legs, inactive, adjusting, plan.allowances]);
  function change(p: Plan) {
    setPlan(p);
    edit(true);
    setError("");
    setUndo(undefined);
  }
  function update(
    field: "dates" | "numbers" | "allowances",
    index: number,
    value: string | number,
  ) {
    if (field === "allowances") {
      adjust(plan.allowances.map((v, i) => (i === index ? Number(value) : v)));
      return;
    }
    change({
      ...plan,
      [field]: plan[field].map((v, i) => (i === index ? value : v)),
      station: "",
      destination: "",
    });
  }
  async function show(
    pairs: Leg[][],
    index: number,
    p: Plan,
    switching = false,
  ) {
    const selected = pairs[index];
    const result = await assess(selected, p.allowances);
    if (
      switching &&
      (result.usableMin === null ||
        result.usableMin < 15 ||
        result.freshness === "provisional")
    )
      throw Error(
        "This transfer is no longer confirmed. Check the journey again.",
      );
    setPlan({ ...p, station: selected[0].station });
    setSnapshot({ pairs, index, result, allowances: p.allowances });
    edit(false);
    requestAnimationFrame(() =>
      report.current?.scrollIntoView({ block: "start" }),
    );
  }
  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(
        err instanceof Error && err.name === "Error"
          ? err.message
          : "Could not reach or verify Loko. Check station information or try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  async function check(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    if (plan.numbers[0] === plan.numbers[1]) {
      setError("Choose two different trains.");
      return;
    }
    if (Date.now() < next.current) {
      setError("Please wait a moment before checking again.");
      return;
    }
    next.current = Date.now() + 1500;
    setUndo(undefined);
    await run(async () => {
      const [a, b] = await Promise.all(
        plan.numbers.map((number, i) =>
          trainStops(number, plan.dates[i], i === 0),
        ),
      );
      const pairs = connections(a, b);
      if (!pairs.length)
        throw Error(
          "No shared stop with a later departure within 24 hours. Check the train numbers, direction and start dates.",
        );
      const match = pairs.findIndex(([leg]) => leg.station === plan.station);
      if (plan.station && match < 0)
        throw Error(
          "The chosen transfer stop is unavailable on these runs. Check the dates or select other trains.",
        );
      await show(pairs, Math.max(0, match), plan);
    });
  }
  function choose(train: Leg, destination: string) {
    if (!legs || !snapshot) return;
    run(async () => {
      await show(
        [[legs[0], train]],
        0,
        {
          ...plan,
          numbers: [legs[0].train, train.train],
          dates: [legs[0].start, train.start],
          destination,
        },
        true,
      );
      setUndo({ snapshot, plan });
    });
  }
  return (
    <div className="live">
      <div className="plannerHero">
        <span className="kicker">
          <Radio /> Indian Railways · IST
        </span>
        <h1>Will I make my train?</h1>
        <p>Check your transfer and find a later train if time is tight.</p>
        <a className="tryExample winterEntry" href="#winter">
          <CloudFog /> Try winter delays
        </a>
        <a className="tryExample" href="#learn">
          Try a sample journey <ArrowRight size={16} />
        </a>
      </div>
      <section className="card planner">
        <div className="between">
          <h2>
            {finder === null
              ? "Your journey"
              : finder
                ? "Find an outgoing train"
                : "Find an incoming train"}
          </h2>
          {finder !== null ? (
            <button className="link" onClick={() => find(null)}>
              <ArrowLeft /> Back
            </button>
          ) : (
            <a className="link" href="#journey">
              Try the replay <ArrowRight />
            </a>
          )}
        </div>
        {finder !== null ? (
          <Finder
            key={finder}
            initial={
              finder ? [plan.station, plan.destination] : ["", plan.station]
            }
            today={today()}
            clock={clock}
            select={(train) => {
              const numbers = [...plan.numbers],
                dates = [...plan.dates];
              numbers[finder] = train.train;
              dates[finder] = train.start;
              change({
                ...plan,
                numbers,
                dates,
                station: finder ? train.station : train.destination,
                destination: finder ? train.destination : plan.destination,
              });
              find(null);
            }}
          />
        ) : (
          <form onSubmit={check}>
            <p>
              Enter each train’s number and the date it leaves its first
              station. We’ll find your shared stops.
            </p>
            <div className="routes">
              {["Incoming", "Outgoing"].map((label, i) => (
                <fieldset key={label} disabled={busy}>
                  <div className="between">
                    <strong>
                      <TrainFront />
                      {label} train
                    </strong>
                    <button
                      type="button"
                      className="link"
                      onClick={() => find(i)}
                    >
                      <Search />
                      Find train
                    </button>
                  </div>
                  <div className="fields">
                    <label>
                      Train number
                      <input
                        aria-label={label + " train number"}
                        type="text"
                        required
                        pattern="[0-9]{5}"
                        maxLength={5}
                        title="Five-digit train number"
                        inputMode="numeric"
                        placeholder={i ? "e.g. 12045" : "e.g. 11842"}
                        value={plan.numbers[i]}
                        onChange={(e) => update("numbers", i, e.target.value)}
                      />
                    </label>
                    <label>
                      Start date
                      <input
                        aria-label={label + " start date"}
                        type="date"
                        required
                        value={plan.dates[i]}
                        onChange={(e) => update("dates", i, e.target.value)}
                      />
                    </label>
                  </div>
                </fieldset>
              ))}
            </div>
            <details>
              <summary>
                <SlidersHorizontal />
                Transfer time · {Number.isFinite(required)
                  ? required
                  : "—"} min <span>Edit</span>
              </summary>
              <fieldset disabled={busy} className="budget">
                <div className="scenarios">
                  {[
                    { name: "Light bag", times: [8, 5, 3] },
                    { name: "Suitcases", times: [12, 8, 4] },
                    { name: "Extra time", times: [15, 10, 5] },
                  ].map(({ name, times }) => (
                    <button
                      type="button"
                      key={name}
                      aria-pressed={times.every(
                        (v, i) => v === plan.allowances[i],
                      )}
                      onClick={() => adjust(times)}
                    >
                      {name}
                      <strong>{times.reduce((a, b) => a + b, 0)} min</strong>
                    </button>
                  ))}
                </div>
                {["Walking", "Luggage", "Boarding"].map((label, i) => (
                  <div className="budgetRow" key={label}>
                    <label htmlFor={"adjust" + i}>{label}</label>
                    <input
                      id={"adjust" + i}
                      type="range"
                      min={0}
                      max={Math.max(60, plan.allowances[i] || 0)}
                      value={plan.allowances[i] || 0}
                      onChange={(e) =>
                        update("allowances", i, e.target.valueAsNumber)
                      }
                    />
                    <input
                      aria-label={label + " (min)"}
                      type="number"
                      min={0}
                      max={1440}
                      required
                      value={
                        Number.isNaN(plan.allowances[i])
                          ? ""
                          : plan.allowances[i]
                      }
                      onChange={(e) =>
                        update("allowances", i, e.target.valueAsNumber)
                      }
                    />
                  </div>
                ))}
                <p role="status">
                  {Number.isFinite(required)
                    ? "Allow " +
                      required +
                      " minutes between trains. " +
                      (required < 5 || required > 90
                        ? "Historical estimates need 5–90 minutes."
                        : "")
                    : "Enter all three times in minutes."}
                </p>
                <div className="preference">
                  {preferred && (
                    <button
                      type="button"
                      className="link"
                      onClick={() => adjust(preferred)}
                    >
                      Use saved · {preferred.reduce((a, b) => a + b, 0)} min
                    </button>
                  )}
                  {JSON.stringify(preferred) !==
                    JSON.stringify(plan.allowances) && (
                    <button
                      className="link"
                      type="button"
                      disabled={!validTimes(plan.allowances)}
                      onClick={() => storeTimes(plan.allowances)}
                    >
                      Remember on this device
                    </button>
                  )}
                  {preferred && (
                    <button
                      className="link"
                      type="button"
                      onClick={() => storeTimes(null)}
                    >
                      Forget times
                    </button>
                  )}
                </div>
              </fieldset>
            </details>
            {storageError && <small>Browser storage is unavailable.</small>}
            <div className="submitPlan">
              <button disabled={busy} className="primary">
                {snapshot ? <RefreshCw /> : <Radio />}
                {busy
                  ? "Checking…"
                  : snapshot
                    ? "Check again"
                    : "Check live status"}
              </button>
              <small>
                Only on request, train numbers and dates go to{" "}
                <a
                  href="https://loko.devh.in/docs"
                  target="_blank"
                  rel="noreferrer"
                >
                  Loko
                </a>
                . No account or PNR needed.
              </small>
            </div>
            {saved && (
              <div className="between stored">
                <button
                  className="link"
                  disabled={busy}
                  type="button"
                  onClick={() => change(saved)}
                >
                  Saved · {saved.numbers.join(" → ")}
                </button>
                <button type="button" className="link" onClick={forget}>
                  Remove
                </button>
              </div>
            )}
          </form>
        )}
      </section>
      {error && <p role="alert">{error}</p>}
      {!legs && <Watch />}
      {legs && result && snapshot && (
        <section
          className="card report"
          ref={report}
          aria-label="Transfer report"
        >
          <div className="between">
            <h2>
              <Clock3 />
              Change at {legs[0].station}
            </h2>
            {!previous && (
              <button className="link" onClick={remember}>
                {isSaved ? <Check /> : <Bookmark />}
                {isSaved ? "Saved" : "Save journey"}
              </button>
            )}
          </div>
          {undo && !previous && (
            <p role="status">
              Switched to {legs[1].train} in your plan. No booking was made.{" "}
              <button
                className="link"
                onClick={() =>
                  run(async () => {
                    await show(
                      undo.snapshot.pairs,
                      undo.snapshot.index,
                      undo.plan,
                    );
                    setUndo(undefined);
                  })
                }
              >
                Undo
              </button>
            </p>
          )}
          {snapshot.pairs.length > 1 && !previous && (
            <label className="interchange">
              Choose a shared stop
              <select
                value={snapshot.index}
                onChange={(e) =>
                  run(() =>
                    show(snapshot.pairs, Number(e.target.value), {
                      ...plan,
                      destination: "",
                    }),
                  )
                }
              >
                {snapshot.pairs.map(([a, b], i) => (
                  <option key={a.station} value={i}>
                    {a.station} · {clock(a.scheduled)} → {clock(b.scheduled)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div
            aria-live="polite"
            className={
              "resultBand " +
              (previous || result.usableMin === null
                ? "unknown"
                : result.usableMin < 0
                  ? "risk"
                  : result.usableMin < 15
                    ? "tight"
                    : "")
            }
          >
            <h3>
              {previous
                ? "Previous report"
                : result.usableMin === null
                  ? "Unable to confirm"
                  : status[result.status]}
            </h3>
            {previous ? (
              <p>Last known times only. Check again for a current result.</p>
            ) : result.usableMin === null ? (
              <p>{waiting[result.freshness]} Confirm at the station.</p>
            ) : (
              <p className="verdict">
                {result.freshness === "provisional" ? "Provisional · " : ""}
                {result.usableMin === 0
                  ? "No spare time"
                  : Math.abs(result.usableMin) +
                    " min " +
                    (result.usableMin < 0 ? "short" : "to spare")}{" "}
                after allowing {required} min.
              </p>
            )}
            {!previous && (
              <small>
                Scheduled gap {(legs[1].scheduled - legs[0].scheduled) / 60} min
                · Your transfer needs {required} min
              </small>
            )}
          </div>
          <div className="routes">
            {legs.map((leg, i) => (
              <div key={leg.train} className="reportLeg">
                <strong>
                  {i ? "Departure" : "Arrival"} · {leg.train}
                </strong>
                {leg.title && <small>{leg.title}</small>}
                <h3>{leg.expected ? clock(leg.expected) : "Timetable only"}</h3>
                <p>Scheduled {clock(leg.scheduled)}</p>
                <small>
                  {leg.observed
                    ? "Provider update " +
                      clock(Date.parse(leg.observed) / 1000) +
                      (previous ? "" : " · " + result.ages[i] + " min ago")
                    : "Live estimate unavailable"}
                </small>
              </div>
            ))}
          </div>
          {!previous && (
            <>
              <div className="nextMove">
                <b>Next step</b>
                <p>
                  {result.usableMin === null
                    ? "Refresh train times and confirm departure with station staff."
                    : result.usableMin < 15
                      ? "Compare later trains now. Check your ticket before switching."
                      : "Confirm the platform and watch for changes."}
                </p>
                <small>
                  Arrival delay{" "}
                  {legs[0].expected === null || result.usableMin === null
                    ? "unconfirmed"
                    : (legs[0].expected - legs[0].scheduled) / 60 + " min"}{" "}
                  · Estimated gap{" "}
                  {result.usableMin === null
                    ? "unknown"
                    : result.usableMin + required + " min"}
                </small>
              </div>
              <Fog
                key={JSON.stringify([
                  legs[0].train,
                  legs[1].train,
                  legs[0].station,
                  legs[0].expected,
                  legs[0].scheduled,
                  plan.destination,
                  result.usableMin === null,
                ])}
                legs={legs}
                stale={result.usableMin === null}
                destination={plan.destination}
              />
              <Alternatives
                key={legs[0].station + legs[1].train}
                legs={legs}
                clock={clock}
                allowances={plan.allowances}
                preferred={plan.destination}
                onDestination={(destination) =>
                  setPlan((p) => ({ ...p, destination }))
                }
                choose={choose}
              />
              <h2>
                <ChartNoAxesCombined />
                Historical risk
              </h2>
              {score == null ? (
                <p>
                  No validated estimate for this transfer. The model covers
                  exact timetable pairs across India with 5–90 minutes of
                  transfer time.
                </p>
              ) : (
                <>
                  <div className="score">
                    <strong>{Math.round(score * 100)}%</strong>
                    <progress
                      aria-label="Historical shortfall probability"
                      value={score}
                      max={1}
                    />
                  </div>
                  <p>
                    Historical chance of less than{" "}
                    {result.historical.requiredMin} minutes between these trains
                    based on {result.historical.pairedObservations} paired runs.
                    Current delays affect your margin only.
                  </p>
                </>
              )}
              <Watch payload={{ legs, allowances: plan.allowances }} />
              <details>
                <summary>How the margin works</summary>
                <p>
                  We subtract {plan.allowances[0]} min walking,{" "}
                  {plan.allowances[1]} min for luggage and {plan.allowances[2]}{" "}
                  min for boarding from your estimated time between trains.
                  Reports aged 15–29 minutes are provisional. At 30 minutes the
                  live margin expires.
                </p>
              </details>
            </>
          )}
        </section>
      )}
      <p className="note">
        Confirm times, tickets and platforms with station staff before
        travelling. Saved journeys stay in this browser.
      </p>
    </div>
  );
}
