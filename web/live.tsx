import { useEffect, useRef, useState, FormEvent } from "react";
import {
  TrainFront,
  Clock3,
  Radio,
  ChartNoAxesCombined,
  RefreshCw,
  Info,
} from "lucide-react";
import { Leg, trainStatus } from "./loko";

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
type Assessment = {
  status: string;
  usableMin: number | null;
  freshness: string;
  ages: (number | null)[];
  historical: { shortfallProbability: number | null };
};
const waiting: Record<string, string> = {
  past: "The departure time has passed.",
  missing: "A live estimate or observation time is missing.",
  stale: "An update is at least 30 minutes old.",
};
const status: Record<string, string> = {
  LIKELY_TO_MISS: "Likely to miss",
  TIGHT: "Tight",
  WATCH: "Watch",
  COMFORTABLE: "Comfortable",
};

async function assess(legs: Leg[]): Promise<Assessment> {
  const res = await fetch("/live/assessment", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ legs }),
  });
  if (!res.ok)
    throw Error(
      "Check both train dates. New Delhi departure must follow arrival on the same day, with valid timestamps.",
    );
  return res.json();
}

export function Live() {
  const [snapshot, setSnapshot] = useState<{
    legs: Leg[];
    result: Assessment;
  }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [edited, edit] = useState(false);
  const next = useRef(0);
  const legs = snapshot?.legs;
  // Age the cached reports on loopback only. Never refresh Loko in the background.
  useEffect(() => {
    if (!legs || busy || error || edited) return;
    let current = true;
    async function age() {
      try {
        const result = await assess(legs!);
        if (current) setSnapshot({ legs: legs!, result });
      } catch {
        if (current)
          setError(
            "Cannot verify the age of the previous report. Check again.",
          );
      }
    }
    const timer = setInterval(age, 30000);
    document.addEventListener("visibilitychange", age);
    return () => {
      current = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", age);
    };
  }, [legs, busy, error, edited]);

  async function check(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    if (Date.now() < next.current) {
      setError("Please wait a moment before checking again.");
      return;
    }
    const data = new FormData(e.currentTarget);
    const values = ["Incoming", "Outgoing"].map((label) => [
      String(data.get(label)),
      String(data.get(label + " date")),
    ]);
    if (values[0][0] === values[1][0]) {
      setError("Choose two different trains.");
      return;
    }
    next.current = Date.now() + 1500;
    setBusy(true);
    setError("");
    edit(false);
    try {
      const reports = await Promise.all(
        values.map(([number, start], i) => trainStatus(number, start, i === 0)),
      );
      const result = await assess(reports);
      setSnapshot({ legs: reports, result });
    } catch (err) {
      setError(
        err instanceof Error && err.name === "Error"
          ? err.message
          : "Could not reach or verify Loko. Try again or check station information.",
      );
    } finally {
      setBusy(false);
    }
  }
  const result = snapshot?.result;
  const score = result?.historical.shortfallProbability;
  const previous = !!error || busy || edited;
  return (
    <div className="live">
      <div className="intro">
        <h1>Live transfer check</h1>
        <p>New Delhi (NDLS) · Local times in IST · 16-minute transfer</p>
      </div>
      <form
        className="card"
        onSubmit={check}
        onChange={() => {
          edit(true);
          setError("");
        }}
      >
        <div className="routes">
          {["Incoming", "Outgoing"].map((label, i) => (
            <fieldset key={label} disabled={busy}>
              <legend>
                <TrainFront />
                {label} train
              </legend>
              <div className="fields">
                <label>
                  Train number
                  <input
                    aria-label={label + " train number"}
                    name={label}
                    type="text"
                    required
                    pattern="[0-9]{5}"
                    maxLength={5}
                    title="Five-digit train number"
                    inputMode="numeric"
                    defaultValue={i ? "12045" : "11842"}
                  />
                </label>
                <label>
                  Start date
                  <input
                    aria-label={label + " start date"}
                    name={label + " date"}
                    type="date"
                    required
                    defaultValue={today()}
                  />
                </label>
              </div>
            </fieldset>
          ))}
        </div>
        <p>
          Use the date each train leaves its first station. Checking sends train
          numbers and start dates from your browser to{" "}
          <a href="https://loko.devh.in/docs" target="_blank" rel="noreferrer">
            Loko
          </a>
          , a third-party service. No automatic live requests.
        </p>
        <button disabled={busy} className="primary">
          {snapshot ? <RefreshCw /> : <Radio />}
          {busy
            ? "Checking trains…"
            : snapshot
              ? "Check again"
              : "Check live status"}
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      <div aria-live="polite">
        {legs && result && (
          <section className="card report">
            <h2>
              <Clock3 />
              {previous
                ? "Previous report"
                : result.usableMin === null
                  ? "Unable to confirm"
                  : status[result.status]}
            </h2>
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
                after allowing 16 min.
              </p>
            )}
            <div className="routes">
              {legs.map((leg, i) => (
                <div key={leg.train} className="reportLeg">
                  <strong>
                    {i ? "Departure" : "Arrival"} · {leg.train}
                  </strong>
                  <h3>
                    {leg.expected ? clock(leg.expected) : "Timetable only"}
                  </h3>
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
                <h2>
                  <ChartNoAxesCombined />
                  Historical risk
                </h2>
                {score == null ? (
                  <p>
                    No historical estimate for this exact train pair and
                    timetable.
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
                      Historical chance of less than 16 minutes between these
                      trains on completed, reported runs. Based on scheduled
                      times only. Today’s delays change the transfer margin, not
                      this baseline.
                    </p>
                  </>
                )}
                <details>
                  <summary>
                    <Info />
                    How to read this check
                  </summary>
                  <p>
                    The margin subtracts 8 minutes for walking, 5 for luggage
                    and 3 for boarding from the time between both estimates.
                    Reports aged 15–29 minutes are provisional. At 30 minutes we
                    stop showing a margin. The historical model cannot confirm
                    boarding or cancellations.
                  </p>
                </details>
              </>
            )}
          </section>
        )}
      </div>
      <p className="note">
        Live estimates can change. Confirm service status and platforms with
        station staff before travelling.
      </p>
    </div>
  );
}
