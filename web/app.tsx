import { Winter } from "./winter";
import { Live } from "./live";
import { useState, useEffect, useRef, FormEvent, ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  ArrowRightLeft,
  CalendarDays,
  ChevronDown,
  CircleHelp,
  Clock3,
  Footprints,
  Info,
  Luggage,
  Pause,
  Play,
  RotateCcw,
  SlidersHorizontal,
  TrainFront,
  TriangleAlert,
  X,
  ChartNoAxesCombined,
  Check,
  MapPin,
  DoorOpen,
} from "lucide-react";
import "./style.css";

const defaults = {
  walkMin: 8,
  personalMin: 5,
  boardingMin: 3,
  custom: null as number[] | null,
};
type Settings = typeof defaults;
type Frame = {
  clock: string;
  incoming: { expectedAt: string };
  outgoing: { expectedAt: string };
  decision: {
    status: string;
    availableMin: number;
    usableMin: number;
    requiredMin: number;
    ages: number[];
  };
  alternatives: { id: string; expectedAt: string; usableMin: number }[];
  alerts: string[];
};
const steps = ["On schedule", "15 min delay", "35 min delay", "Recovery"];
const labels: Record<string, string> = {
  WATCH: "Watch",
  TIGHT: "Tight",
  LIKELY_TO_MISS: "Likely to miss",
  COMFORTABLE: "Comfortable",
  RECOVERED: "Recovered",
};
const storageKey = "railguard-preview-v1";
const time = (stamp: string) => stamp.slice(11, 16);
const signed = (n: number) => (n > 0 ? "+" + n : String(n).replace("-", "−"));
const minutes = (s: string) => Number(s.slice(0, 2)) * 60 + Number(s.slice(3));

async function post<T>(route: string, body: object): Promise<T> {
  const response = await fetch(route, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw Error();
  return response.json();
}
function restore() {
  try {
    const value = JSON.parse(localStorage.getItem(storageKey) || "null");
    if (value?.settings && [0, 1, 2, 3].includes(value.index)) return value;
  } catch {}
  return { settings: defaults, index: 2 };
}
function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = ref.current!;
    node.showModal();
    return () => node.close();
  }, []);
  return (
    <dialog ref={ref} aria-label={title} onCancel={close}>
      <div className="between">
        <h2>{title}</h2>
        <button className="icon" aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
function Editor({
  settings,
  frame,
  apply,
  close,
}: {
  settings: Settings;
  frame: Frame;
  apply: (s: Settings) => void;
  close: () => void;
}) {
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const times = ["incoming", "outgoing"].map((k) =>
      minutes(String(form.get(k))),
    );
    const unchanged =
      times[0] === minutes(time(frame.incoming.expectedAt)) &&
      times[1] === minutes(time(frame.outgoing.expectedAt));
    apply({
      walkMin: Number(form.get("walkMin")),
      personalMin: Number(form.get("personalMin")),
      boardingMin: Number(form.get("boardingMin")),
      custom: unchanged ? settings.custom : times,
    });
  }
  return (
    <Modal title="Edit transfer" close={close}>
      <form onSubmit={submit}>
        <p>New Delhi · 20 Dec 2026 · IST</p>
        <div className="fields">
          {(["incoming", "outgoing"] as const).map((name, i) => (
            <label key={name}>
              {i ? "Departure" : "Arrival"}
              <input
                required
                type="time"
                name={name}
                defaultValue={time(frame[name].expectedAt)}
              />
            </label>
          ))}
        </div>
        <p>
          Changing train times creates a custom snapshot. Restart the replay to
          restore the timetable.
        </p>
        <div className="fields">
          {(["walkMin", "personalMin", "boardingMin"] as const).map(
            (name, i) => (
              <label key={name}>
                {["Walk", "Luggage", "Boarding"][i]} (min)
                <input
                  required
                  type="number"
                  min="0"
                  max="1440"
                  name={name}
                  defaultValue={settings[name]}
                />
              </label>
            ),
          )}
        </div>
        <button className="primary">Apply changes</button>
      </form>
    </Modal>
  );
}
const example = {
  station: "NDLS",
  incoming: "12138",
  outgoing: "12015",
  arrivalIST: "04:55",
  departureIST: "06:10",
  requiredMin: 16,
};
type Score = {
  shortfallProbability: number | null;
  pairedObservations: number;
  sensitivity?: { minutes: number; probability: number }[];
};
const samples = [
  ["New Delhi", "NDLS", "12138", "04:55", "12015", "06:10"],
  ["Pune", "PUNE", "11009", "21:50", "99834", "22:10"],
  ["Chennai", "MAS", "12163", "16:10", "16203", "16:35"],
  ["Howrah", "HWH", "12024", "13:25", "13465", "14:00"],
  ["Bengaluru", "SBC", "12090", "09:50", "20676", "10:00"],
  ["Guwahati", "GHY", "15959", "15:05", "15754", "15:20"],
  ["Mumbai", "CSMT", "10104", "21:45", "12322", "22:15"],
  ["Jaipur", "JP", "12413", "16:00", "74861", "16:40"],
].map(([city, station, incoming, arrivalIST, outgoing, departureIST]) => ({
  city,
  pair: {
    station,
    incoming,
    arrivalIST,
    outgoing,
    departureIST,
    requiredMin: 16,
  },
}));
const lesson = samples.find((s) => s.pair.station === "PUNE")!.pair;
const scheduledMinutes =
  (Date.parse("2000-01-01T" + lesson.departureIST + ":00Z") -
    Date.parse("2000-01-01T" + lesson.arrivalIST + ":00Z")) /
  60000;
function Historical({ guided = false }: { guided?: boolean }) {
  const [minutes, setMinutes] = useState(16);
  const [pair, setPair] = useState(() => {
    if (guided) return lesson;
    try {
      return (
        (JSON.parse(sessionStorage.getItem("historical-pair") || "null") as
          | typeof example
          | null) || example
      );
    } catch {
      return example;
    }
  });
  useEffect(() => {
    try {
      if (!guided)
        sessionStorage.setItem("historical-pair", JSON.stringify(pair));
    } catch {}
  }, [pair, guided]);
  const [result, setResult] = useState<Score>();
  const [edit, setEdit] = useState(false);
  const [error, setError] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    let current = true;
    setResult(undefined);
    setError(false);
    post<Score>("/v1/historical-shortfall", pair)
      .then((r) => {
        if (current) setResult(r);
      })
      .catch(() => {
        if (current) setError(true);
      });
    return () => {
      current = false;
    };
  }, [pair, attempt]);
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setPair({
      ...example,
      station: String(form.get("station")).trim().toUpperCase(),
      incoming: String(form.get("incoming")),
      outgoing: String(form.get("outgoing")),
      arrivalIST: String(form.get("arrivalIST")),
      departureIST: String(form.get("departureIST")),
    });
    setEdit(false);
  }
  const score = result?.sensitivity?.[minutes - 5]?.probability;
  const pct = score == null ? null : Math.round(100 * score);
  return (
    <section className="card" id="history">
      {guided ? (
        <h2>
          <TrainFront /> Pune Junction · IST
        </h2>
      ) : (
        <>
          <div className="between">
            <h2>
              <ChartNoAxesCombined />
              Historical risk
            </h2>
            <button className="link" onClick={() => setEdit(true)}>
              Change pair
            </button>
          </div>
          <label className="sample">
            Explore a timetable
            <select
              value={
                samples.find((s) =>
                  Object.entries(s.pair).every(
                    ([k, v]) => pair[k as keyof typeof pair] === v,
                  ),
                )?.pair.station || ""
              }
              onChange={(e) =>
                setPair(
                  samples.find((s) => s.pair.station === e.target.value)!.pair,
                )
              }
            >
              <option disabled value="">
                Custom · {pair.station}
              </option>
              {samples.map((s) => (
                <option key={s.pair.station} value={s.pair.station}>
                  {s.city} · {s.pair.station}
                </option>
              ))}
            </select>
          </label>
        </>
      )}
      <div className="pair">
        <TrainFront size={17} />
        {pair.incoming} · {pair.arrivalIST}
        <ArrowRight size={16} />
        {pair.outgoing} · {pair.departureIST}
      </div>
      {guided && (
        <>
          <p>
            You arrive on {pair.incoming} and leave on {pair.outgoing}. Choose
            how much time you need to change trains.
          </p>
          <div className="scenarios">
            {[
              [16, "Light bag"],
              [24, "Suitcases"],
              [30, "Extra time"],
            ].map(([m, label]) => (
              <button
                key={m}
                aria-pressed={minutes === m}
                onClick={() => setMinutes(Number(m))}
              >
                {label}
                <strong>{m} min</strong>
              </button>
            ))}
          </div>
          <p role="status">
            If both trains run on time,{" "}
            {minutes === scheduledMinutes
              ? "you have exactly enough time."
              : minutes < scheduledMinutes
                ? "you have " +
                  (scheduledMinutes - minutes) +
                  " minutes to spare."
                : "you are " + (minutes - scheduledMinutes) + " minutes short."}
          </p>
        </>
      )}
      <div aria-live="polite">
        {error ? (
          <button className="link" onClick={() => retry(attempt + 1)}>
            Couldn’t load estimate. Retry
          </button>
        ) : !result ? (
          <p>Checking timetable…</p>
        ) : pct === null ? (
          <p>
            No estimate for this exact pair and schedule.{" "}
            {!guided && (
              <button className="link" onClick={() => setPair(example)}>
                Use example
              </button>
            )}
          </p>
        ) : (
          <div className={pct >= 50 ? "gauge high" : "gauge"}>
            <svg
              viewBox="0 0 110 110"
              role="img"
              aria-label={pct + " percent historical shortfall probability"}
            >
              <circle cx="55" cy="55" r="48" />
              <circle
                cx="55"
                cy="55"
                r="48"
                pathLength="100"
                strokeDasharray={pct + " 100"}
                transform="rotate(-90 55 55)"
              />
              <text x="55" y="63" textAnchor="middle">
                {pct}%
              </text>
            </svg>
            <div>
              <strong>Chance of less than {minutes} min</strong>
              <p>
                {guided
                  ? "In about " +
                    pct +
                    " out of 100 similar connections, the gap could be too short. Delays to either train can change it."
                  : "Between arrival and departure on completed, reported runs."}
              </p>
            </div>
          </div>
        )}
      </div>
      <div className="timeBudget">
        <label>
          <span className="between">
            Time you need <strong>{minutes} min</strong>
          </span>
          <input
            type="range"
            aria-label="Time you need"
            min="5"
            max="90"
            value={minutes}
            onChange={(e) => setMinutes(Number(e.target.value))}
          />
        </label>
        <div className="between">
          <small>5 min</small>
          <small>90 min</small>
        </div>
        <p>Include walking, luggage and boarding time.</p>
      </div>
      <details>
        <summary>
          <Info />
          How this estimate works
          <ChevronDown />
        </summary>
        <p>
          The model compares historical delay patterns for this schedule and
          calibrates them against reported transfer windows across India. It
          cannot tell whether a passenger boarded or if a train runs today.
        </p>
        {result && pct !== null && (
          <p>
            {result.pairedObservations} paired runs in training. Model tested
            1–14 Dec 2026.
          </p>
        )}
        <p>
          Source: pjay-in, Indian Railways delays · CC BY 4.0. The replay does
          not affect this estimate.
        </p>
      </details>
      {edit && (
        <Modal title="Historical train pair" close={() => setEdit(false)}>
          <form onSubmit={submit}>
            <p>
              Scheduled times in IST · 10–120 minutes apart, including overnight
            </p>
            <label>
              Station code
              <input
                required
                name="station"
                defaultValue={pair.station}
                pattern="[a-zA-Z]{1,5}"
              />
            </label>
            {(["incoming", "outgoing"] as const).map((name, i) => {
              const key = i ? "departureIST" : "arrivalIST";
              return (
                <div className="fields" key={name}>
                  <label>
                    {i ? "Outgoing" : "Incoming"} train
                    <input
                      required
                      name={name}
                      defaultValue={pair[name]}
                      inputMode="numeric"
                      pattern="[0-9]{5}"
                      title="Five-digit train number"
                    />
                  </label>
                  <label>
                    {i ? "Departure" : "Arrival"}
                    <input
                      name={key}
                      type="time"
                      required
                      defaultValue={pair[key]}
                    />
                  </label>
                </div>
              );
            })}
            <p>Only exact historical schedules have estimates.</p>
            <button className="primary">Check probability</button>
          </form>
        </Modal>
      )}
    </section>
  );
}
function App() {
  const [initial] = useState(restore);
  const [settings, setSettings] = useState<Settings>(initial.settings);
  const [index, setIndex] = useState<number>(initial.index);
  const [snapshot, setSnapshot] = useState<{
    settings: Settings;
    frames: Frame[];
  }>();
  const frames = snapshot?.settings === settings ? snapshot.frames : [];
  const [playing, play] = useState(false);
  const [dialog, open] = useState("");
  const [paused, setPaused] = useState(false);
  const [failed, fail] = useState(false);
  const [attempt, retry] = useState(0);
  const [hash, setHash] = useState(location.hash || "#live");
  useEffect(() => {
    const changed = () => {
      setHash(location.hash || "#live");
      play(false);
      requestAnimationFrame(() => {
        if (["#live", "#history", "#learn", "#winter"].includes(location.hash))
          window.scrollTo(0, 0);
        else document.getElementById(location.hash.slice(1))?.scrollIntoView();
      });
    };
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, []);
  useEffect(() => {
    let current = true;
    fail(false);

    post<Frame[]>("/preview", settings)
      .then((data) => {
        if (current) setSnapshot({ settings, frames: data });
      })
      .catch(() => {
        if (current) fail(true);
      });
    return () => {
      current = false;
    };
  }, [settings, attempt]);
  useEffect(() => {
    if (frames.length)
      try {
        localStorage.setItem(storageKey, JSON.stringify({ settings, index }));
      } catch {}
  }, [settings, index, frames]);
  useEffect(() => {
    if (!playing || !frames.length) return;
    if (index === 3) {
      play(false);
      setPaused(false);
      return;
    }
    const timer = setTimeout(() => setIndex((i) => i + 1), 3200);
    return () => clearTimeout(timer);
  }, [index, playing, frames]);
  function select(i: number) {
    play(false);
    setPaused(false);
    setIndex(i);
  }
  function reset() {
    select(0);
    setSettings(defaults);
  }
  const frame = frames[settings.custom ? 0 : index];
  if (failed)
    return (
      <main className="card">
        <h2>Journey unavailable</h2>
        <p>Check that the local server is running.</p>
        <button
          className="primary"
          onClick={() => {
            reset();
            retry(attempt + 1);
          }}
        >
          Retry with defaults
        </button>
      </main>
    );
  if (!frame) return <main role="status">Loading journey…</main>;
  const { decision: d } = frame;
  const margin = d.usableMin;
  const alert = margin < 0;
  const factors = [
    { icon: Footprints, label: "Walking", value: settings.walkMin },
    { icon: Luggage, label: "Luggage", value: settings.personalMin },
    { icon: DoorOpen, label: "Boarding", value: settings.boardingMin },
  ];
  function show(name: string) {
    play(false);
    open(name);
  }
  return (
    <>
      <header id="journey">
        <div className="wrap">
          <a className="brand" href="#live">
            <img src="/mark.svg" width="31" alt="" />
            RailGuard
          </a>
          <nav>
            {[
              ["live", "Live check"],
              ["journey", "Journey replay"],
              ["history", "Historical risk"],
            ].map(([key, label]) => (
              <a
                key={key}
                onClick={() => play(false)}
                href={"#" + key}
                aria-current={
                  (hash || "#journey") === "#" + key ? "location" : undefined
                }
              >
                {label}
              </a>
            ))}
          </nav>
          <div className="tools">
            <span className="badge">
              <span />
              {["#live", "#history", "#learn"].includes(hash)
                ? "India · IST"
                : "Simulation"}
            </span>
            <button
              aria-label="Help"
              className="icon"
              onClick={() => show("help")}
            >
              <CircleHelp />
            </button>
          </div>
        </div>
      </header>
      <main className="wrap">
        {hash === "#live" ? (
          <Live />
        ) : hash === "#winter" ? (
          <Winter />
        ) : hash === "#learn" ? (
          <div className="explorer">
            <span className="kicker">
              Guided example · Historical timetable
            </span>
            <h1>Can you change trains in {scheduledMinutes} minutes?</h1>
            <p>
              Start with a light bag, then try suitcases. Watch how the same two
              trains can give you a different chance of having enough time.
            </p>
            <Historical key="lesson" guided />
            <div className="lessonLinks">
              <a href="#live">Check my journey →</a>
              <a href="#history">Explore other cities →</a>
            </div>
          </div>
        ) : hash === "#history" ? (
          <div className="explorer">
            <h1>Will I have enough time?</h1>
            <p>
              Choose a sample or enter your trains. Adjust the time you need to
              see how often the connection could fall short.
            </p>
            <Historical />
          </div>
        ) : (
          <>
            <div className="between intro">
              <div>
                <h1>New Delhi transfer</h1>
                <div className="meta">
                  <span>
                    Lucknow <ArrowRight /> Jaipur
                  </span>
                  <span>
                    <CalendarDays />
                    20 Dec 2026
                  </span>
                  <span>
                    <Clock3 />
                    {time(frame.clock)} IST
                  </span>
                </div>
              </div>
              <button
                className="outline"
                aria-label="Edit transfer"
                onClick={() => show("edit")}
              >
                <SlidersHorizontal />
                <span>Edit transfer</span>
              </button>
            </div>
            <div className="hero card">
              <div className="scene">
                <div className="copy" aria-live="polite" aria-atomic="true">
                  <div
                    className={
                      "status " +
                      (alert ? "danger" : margin < 15 ? "amber" : "")
                    }
                  >
                    {alert ? (
                      <TriangleAlert />
                    ) : margin < 15 ? (
                      <Clock3 />
                    ) : (
                      <Check />
                    )}
                    {labels[d.status]}
                  </div>
                  <h2>
                    {margin === 0
                      ? "No spare time"
                      : Math.abs(margin) +
                        " minute" +
                        (Math.abs(margin) === 1 ? "" : "s") +
                        (alert ? " short" : " to spare")}
                  </h2>
                  <p>
                    {d.availableMin < 0 ? (
                      <>
                        Departs <b>{-d.availableMin} min</b> before arrival.
                      </>
                    ) : (
                      <>
                        <b>{d.availableMin} min</b> available{" "}
                        <span className="sep">·</span>{" "}
                        <span className="required">
                          <b>{d.requiredMin} min</b> needed
                        </span>
                      </>
                    )}
                  </p>
                  <a
                    className="primary"
                    href="#later"
                    onClick={() => play(false)}
                  >
                    View later trains <ArrowRight />
                  </a>
                </div>
              </div>
              <div className="replay">
                <div className="replayTitle">
                  <button
                    className="play"
                    aria-label={
                      playing
                        ? "Pause replay"
                        : paused
                          ? "Resume replay"
                          : "Play replay"
                    }
                    onClick={() => {
                      if (playing) {
                        play(false);
                        setPaused(true);
                        return;
                      }
                      if (settings.custom) reset();
                      else if (!paused) setIndex(0);
                      play(true);
                    }}
                  >
                    {playing ? <Pause /> : <Play />}
                  </button>
                  <strong>
                    {settings.custom ? "Custom times" : "Journey replay"}
                  </strong>
                  <button
                    className="icon reset"
                    onClick={reset}
                    aria-label="Reset journey"
                  >
                    <RotateCcw />
                  </button>
                </div>
                {!settings.custom ? (
                  <div className="steps">
                    {steps.map((label, i) => (
                      <button
                        key={i}
                        className={
                          index === i ? "active" : index > i ? "past" : ""
                        }
                        aria-pressed={index === i}
                        onClick={() => select(i)}
                      >
                        <span>{index > i ? <Check /> : i + 1}</span>
                        {i === 3 && frames[3].decision.usableMin < 15
                          ? "Later train"
                          : label}
                      </button>
                    ))}
                  </div>
                ) : (
                  <button className="link" onClick={reset}>
                    Restore scheduled replay
                  </button>
                )}
              </div>
            </div>
            <div className="grid">
              <section className="card connection">
                <div className="between">
                  <h2>
                    <ArrowRightLeft />
                    Your connection
                  </h2>
                  <span className={"margin " + (alert ? "negative" : "")}>
                    {signed(margin)} min
                  </span>
                </div>
                {(["incoming", "outgoing"] as const).map((leg, i) => (
                  <div className="leg" key={leg}>
                    <div className="train">
                      <TrainFront />
                    </div>
                    <div>
                      <strong>
                        {i ? "New Delhi → Jaipur" : "Lucknow → New Delhi"}
                      </strong>
                      <small>
                        DEMO-{i ? "202" : "101"} ·{" "}
                        {d.ages[i] ? d.ages[i] + " min ago" : "Just updated"}
                      </small>
                    </div>
                    <div>
                      <strong>{time(frame[leg].expectedAt)}</strong>
                      <small>{i ? "Departs" : "Arrives"}</small>
                    </div>
                  </div>
                ))}
                <div className="between needed">
                  <strong>Transfer time needed</strong>
                  <b>{d.requiredMin} min</b>
                </div>
                <div className="factors">
                  {factors.map(({ icon: Icon, label, value }) => (
                    <span key={label}>
                      <Icon />
                      {label} <b>{value} min</b>
                    </span>
                  ))}
                </div>
                <details>
                  <summary>
                    <Info />
                    Why this result?
                    <ChevronDown />
                  </summary>
                  <p>
                    {time(frame.outgoing.expectedAt)} departure −{" "}
                    {time(frame.incoming.expectedAt)} arrival = {d.availableMin}{" "}
                    min available. Subtract {d.requiredMin} min for your
                    transfer to get {signed(margin)} min.{" "}
                    {alert
                      ? "The time between trains falls short of your allowance."
                      : margin < 15
                        ? "A margin below 15 minutes is tight."
                        : "You have at least 15 minutes beyond your allowance."}
                  </p>
                  <p>
                    Simulated alerts:{" "}
                    {frame.alerts.map((a) => labels[a]).join(" → ") || "None"}
                  </p>
                </details>
              </section>
              <Historical />
            </div>
            <section id="later" className="card">
              <h2>
                <TrainFront />
                Later trains
              </h2>
              <p>
                New Delhi → Jaipur · Fictional timetable · All services
                unverified
              </p>
              {frame.alternatives.map((option, i) => (
                <div className="option" key={option.id}>
                  <div>
                    <strong>{time(option.expectedAt)} IST</strong>
                    <small>{option.expectedAt.slice(8, 10)} Dec 2026</small>
                  </div>
                  <div>
                    {option.id}
                    {!i && <small className="best">Earliest option</small>}
                  </div>
                  <div>
                    <strong>{signed(option.usableMin)} min</strong>
                    <small>to spare</small>
                  </div>
                </div>
              ))}
              {!frame.alternatives.length && (
                <p>
                  No qualifying departure within 24 hours. Check station
                  information.
                </p>
              )}
              <small>
                Only departures with at least 15 minutes to spare are shown.
                Confirm availability before travelling.
              </small>
            </section>
            <footer>
              <MapPin /> New Delhi (NDLS) · Fictional journey · Simulation only
            </footer>
          </>
        )}{" "}
      </main>
      {dialog === "edit" && (
        <Editor
          settings={settings}
          frame={frame}
          close={() => open("")}
          apply={(s) => {
            setSettings(s);
            open("");
          }}
        />
      )}
      {dialog === "help" && (
        <Modal title="Using RailGuard" close={() => open("")}>
          <p>
            For real trains, open Live check and enter the date each train
            leaves its first station.
          </p>
          <p>
            Play the four-step journey or select a step to see how a delay
            changes your transfer. Edit your walking, luggage and boarding
            allowances to compare later trains.
          </p>
          <p>
            The simulation uses fictional services and a fixed clock. Your
            settings stay in this browser. Reset the journey to clear changes.
          </p>
          <p>
            Historical risk uses a separate real timetable pair. Always check
            current station information.
          </p>
        </Modal>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
