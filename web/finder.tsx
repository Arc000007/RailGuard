import { useState, FormEvent } from "react";
import { Station, resolveStation } from "./station";
import { ArrowRight, Search, ArrowLeftRight } from "lucide-react";
import { searchRoute, Candidate } from "./loko";

export function Finder({
  initial,
  select,
  today,
  clock,
}: {
  initial: string[];
  select: (leg: Candidate) => void;
  today: string;
  clock: (time: number) => string;
}) {
  const [places, setPlaces] = useState(initial);
  function edit(values: string[]) {
    setPlaces(values);
    setError("");
    setTrains(undefined);
  }
  const [trains, setTrains] = useState<Candidate[]>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function find(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const code = (k: string) => resolveStation(String(form.get(k)));
    setError("");
    setTrains(undefined);
    if (!code("from") || !code("to")) {
      setError("Choose a station from the list or enter its exact code.");
      return;
    }
    if (code("from") === code("to")) {
      setError("Choose different station codes.");
      return;
    }
    setBusy(true);
    try {
      const rows = await searchRoute(
        code("from"),
        code("to"),
        String(form.get("date")),
      );
      setTrains(rows.sort((a, b) => a.scheduled - b.scheduled));
    } catch {
      setError(
        "Unable to verify that route. Check station codes and try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <form
      className="finder"
      onSubmit={find}
      onChange={() => {
        setTrains(undefined);
        setError("");
      }}
    >
      <p>Choose the stations for this train and the date you board it.</p>
      <fieldset disabled={busy} className="routePick">
        <Station
          label="From"
          value={places[0]}
          change={(v) => edit([v, places[1]])}
        />
        <button
          type="button"
          className="swap"
          aria-label="Swap stations"
          onClick={() => edit([places[1], places[0]])}
        >
          <ArrowLeftRight size={18} />
        </button>
        <Station
          label="To"
          value={places[1]}
          change={(v) => edit([places[0], v])}
        />
        <label>
          Boarding date
          <input type="date" name="date" defaultValue={today} required />
        </label>
      </fieldset>
      <p>Search sends these station codes and date to Loko.</p>
      <button disabled={busy} className="primary">
        <Search />
        {busy ? "Searching…" : "Search route"}
      </button>
      {error && <p role="alert">{error}</p>}
      {trains && (
        <div className="choices" role="region" aria-label="Timetable results">
          <p>
            {trains.length
              ? trains.length + " exact matches · Unverified timetable"
              : "No exact station matches for this day."}
          </p>
          {trains.map((t) => (
            <button key={t.train} type="button" onClick={() => select(t)}>
              <span>
                <strong>
                  {t.train} · {t.name}
                </strong>
                <small>
                  {t.station} → {t.destination} · Departs {clock(t.scheduled)}
                </small>
              </span>
              <ArrowRight />
            </button>
          ))}
        </div>
      )}
    </form>
  );
}
