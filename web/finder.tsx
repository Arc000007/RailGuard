import { useState, FormEvent } from "react";
import { ArrowRight, Search } from "lucide-react";
import { searchRoute, Candidate } from "./loko";

export function Finder({
  select,
  today,
  clock,
}: {
  select: (leg: Candidate) => void;
  today: string;
  clock: (time: number) => string;
}) {
  const [trains, setTrains] = useState<Candidate[]>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function find(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const code = (k: string) => String(form.get(k)).toUpperCase();
    setError("");
    setTrains(undefined);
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
      <p>
        Enter station codes for one leg. Choose the date you board at the first
        station below. RailGuard calculates the train’s origin date.
      </p>
      <fieldset disabled={busy} className="fields">
        {["from", "to"].map((key, i) => (
          <label key={key}>
            {i ? "To" : "From"}
            <input
              name={key}
              placeholder={i ? "e.g. PUNE" : "e.g. CSMT"}
              required
              pattern="[A-Za-z]{1,5}"
              maxLength={5}
            />
          </label>
        ))}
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
