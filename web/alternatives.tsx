import { withoutPath } from "./loko";
import { useState, useEffect } from "react";
import { TrainFront, Search } from "lucide-react";
import { Leg, Candidate, searchRoute, trainStops } from "./loko";

type Option = {
  train: string;
  scheduled: number;
  departure: number;
  live: boolean;
  age: number | null;
  usableMin: number | null;
  provisional: boolean;
  probability: number | null;
};
type Listing = {
  options: Option[];
  reference: number;
  scheduledReference: boolean;
};
const day = (seconds: number) =>
  new Date((seconds + 19800) * 1000).toISOString().slice(0, 10);
function message(err: unknown) {
  return err instanceof Error && err.name === "Error"
    ? err.message
    : "Could not verify this service. Try another search.";
}

type Props = {
  legs: Leg[];
  clock: (seconds: number) => string;
  allowances: number[];
  choose: (train: Leg, destination: string) => void;
  preferred: string;
  onDestination: (code: string) => void;
};
export function Alternatives(props: Props) {
  const stops = props.legs[1].destinations ?? [];
  if (!stops.length)
    return (
      <p className="backup">
        No downstream stops confirmed. Check station information for
        alternatives.
      </p>
    );
  return <SearchPanel {...props} stops={stops} />;
}
function SearchPanel({
  legs,
  stops,
  clock,
  allowances,
  choose,
  preferred,
  onDestination,
}: Props & { stops: string[] }) {
  const station = legs[0].station;
  const reference =
    legs[1].expected &&
    legs[1].observed &&
    Date.now() - Date.parse(legs[1].observed) < 1800000
      ? legs[1].expected
      : legs[1].scheduled;
  const dates = [day(reference), day(reference + 86400)];
  const [destination, setDestination] = useState(
    stops.includes(preferred) ? preferred : stops[stops.length - 1],
  );
  const [date, setDate] = useState(dates[0]);
  const [trains, setTrains] = useState<Candidate[]>();
  const [listing, setListing] = useState<Listing>();
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState("");
  function clear() {
    setListing(undefined);
    setTrains(undefined);
    setNotice("");
    setFailure("");
  }
  useEffect(() => {
    if (!trains || busy) return;
    let current = true;
    async function refresh() {
      try {
        const candidates = trains!.map(
          ({ name, destinations, ...candidate }) => candidate,
        );
        const response = await fetch("/live/alternatives", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(
            { legs, destination, candidates, allowances },
            withoutPath,
          ),
        });
        if (!response.ok) throw Error();
        const data: Listing = await response.json();
        if (current) {
          setListing(data);
          setFailure("");
        }
      } catch {
        if (current) {
          setListing(undefined);
          setFailure("Unable to assess departures. Search again.");
        }
      }
    }
    refresh();
    const timer = setInterval(refresh, 30000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      current = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [trains, legs, destination, busy, allowances]);
  async function search() {
    clear();
    setBusy("search");
    try {
      setTrains(await searchRoute(station, destination, date));
    } catch (err) {
      setFailure(message(err));
    } finally {
      setBusy("");
    }
  }
  async function verify(candidate: Candidate) {
    setBusy(candidate.train);
    setNotice("");
    setListing(undefined);
    try {
      const report = (
        await trainStops(candidate.train, candidate.start, false)
      ).find((s) => s.station === station);
      if (
        !report ||
        report.departed ||
        report.scheduled !== candidate.scheduled ||
        !report.destinations?.includes(destination)
      )
        throw Error("The live stop or timetable did not match this route.");
      if (!report.expected)
        setNotice(candidate.train + ": no live estimate. Timetable only.");
      setTrains(
        trains!.map((t) => (t === candidate ? { ...candidate, ...report } : t)),
      );
    } catch (err) {
      setNotice(candidate.train + " excluded. " + message(err));
      setTrains(trains!.filter((t) => t !== candidate));
    } finally {
      setBusy("");
    }
  }
  const qualified = listing?.options.filter(
    (o) =>
      o.usableMin !== null &&
      !o.provisional &&
      o.scheduled > legs[0].scheduled &&
      o.scheduled - legs[0].scheduled <= 86400,
  );
  const recommended = qualified?.[0];
  const relaxed = qualified?.reduce(
    (a, b) => (a.usableMin! >= b.usableMin! ? a : b),
    recommended!,
  );
  return (
    <section className="backup" aria-label="Live alternatives">
      <h2>
        <TrainFront />
        Later trains from {station}
      </h2>
      <p>
        Choose your stop on train {legs[1].train}. Search sends the station
        codes and selected departure date to Loko.
      </p>
      <div className="fields">
        <label>
          Destination
          <select
            disabled={!!busy}
            value={destination}
            onChange={(e) => {
              clear();
              setDestination(e.target.value);
              onDestination(e.target.value);
            }}
          >
            {stops.map((code) => (
              <option key={code}>{code}</option>
            ))}
          </select>
        </label>
        <label>
          {station} departure
          <select
            disabled={!!busy}
            value={date}
            onChange={(e) => {
              clear();
              setDate(e.target.value);
            }}
          >
            {dates.map((d) => (
              <option key={d}>{d}</option>
            ))}
          </select>
        </label>
        <button className="primary" disabled={!!busy} onClick={search}>
          <Search />
          {busy === "search" ? "Searching…" : "Find later trains"}
        </button>
      </div>
      {failure && <p role="alert">{failure}</p>}
      {notice && <p role="status">{notice}</p>}
      {busy && busy !== "search" && <p>Checking train {busy}…</p>}
      {listing && !busy && (
        <>
          <p>
            Within 24 hours after {clock(listing.reference)} IST (
            {listing.scheduledReference ? "scheduled" : "estimated"}). Check a
            train for its live margin. Only checked options with at least 15
            minutes to spare qualify.
          </p>
          {!listing.options.length && (
            <p role="status">
              No matching later departures on this date. Try the other date or
              check at the station.
            </p>
          )}
          {listing.options.map((option) => {
            const train = trains!.find(
              (t) =>
                t.train === option.train && t.scheduled === option.scheduled,
            )!;
            return (
              <article
                key={option.train + "-" + option.scheduled}
                className="backupRow"
              >
                <div>
                  {option === recommended && (
                    <strong className="best">
                      Earliest qualifying live option
                    </strong>
                  )}
                  {option === relaxed && qualified && qualified.length > 1 && (
                    <strong className="best">
                      Most transfer time · {option.usableMin} spare minutes
                    </strong>
                  )}
                  <strong>
                    {option.train} · {train.name}
                  </strong>
                  <div>
                    {clock(option.departure)} IST ·{" "}
                    {Math.round((option.departure - listing.reference) / 60)}{" "}
                    min later ·{" "}
                    {option.live ? "Live estimate" : "Unverified timetable"}
                  </div>
                  {option.live && (
                    <small>
                      Scheduled {clock(option.scheduled)} · Updated {option.age}{" "}
                      min ago
                    </small>
                  )}
                  {option.age !== null && !option.live && (
                    <small>Stale estimate · {option.age} min old</small>
                  )}
                  {option.usableMin !== null ? (
                    <b>
                      {option.provisional ? "Provisional · " : ""}+
                      {option.usableMin} min to spare
                    </b>
                  ) : (
                    <small>
                      Live margin unavailable · Scheduled gap{" "}
                      {(option.scheduled - legs[0].scheduled) / 60} min
                    </small>
                  )}
                  <small>
                    {option.probability === null
                      ? "Historical risk unavailable"
                      : Math.round(option.probability * 100) +
                        "% historical shortfall risk"}
                  </small>
                </div>
                <div className="actions">
                  {option.usableMin !== null &&
                    !option.provisional &&
                    option.scheduled > legs[0].scheduled &&
                    option.scheduled - legs[0].scheduled <= 86400 && (
                      <button
                        className="primary"
                        onClick={() => choose(train, destination)}
                      >
                        Use this train
                      </button>
                    )}
                  <button
                    className="outline"
                    disabled={!!busy}
                    aria-label={"Check train " + option.train}
                    onClick={() => verify(train)}
                  >
                    {option.live ? "Refresh" : "Check train"}
                  </button>
                </div>
              </article>
            );
          })}
          <small>
            Historical risk uses scheduled times only. A live check sends the
            train number and origin date to Loko. Tickets, platforms and seat
            availability are not confirmed.
          </small>
        </>
      )}
    </section>
  );
}
