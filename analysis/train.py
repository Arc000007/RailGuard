"""Rebuild the NDLS historical shortfall model and its out-of-time report."""

import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from random import Random
from statistics import mean

from analysis.fetch_history import DAYS, REVISION
from backend.shortfall import MODEL

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = [
    ("2026-10-10", "2026-11-10", "2026-11-14"),
    ("2026-11-14", "2026-11-27", "2026-12-01"),
    ("2026-12-01", "2026-12-15", "2026-12-19"),
]
REQUIRED = 16
MIN_RUNS = 15


def load(folder):
    import duckdb

    db = duckdb.connect()
    db.execute("SET TimeZone='Asia/Kolkata'")
    files = [str(folder / f"{day}.parquet") for day in DAYS]
    checksum = hashlib.sha256()
    for filename in files:
        checksum.update(Path(filename).read_bytes())
    if checksum.hexdigest() != "e4a5865d57057c81a0813ecebc07d04f6b1f508fecdcfe9570ad4beb8687f2c8":
        raise ValueError("Archive differs from the pinned snapshot")
    db.read_parquet(files, filename=True).filter("station_code='NDLS'").create("stops")
    for start, end, freeze in WINDOWS:
        # Filenames identify completion dates. Never use a run completed after
        # a training or calibration freeze, even if its Delhi stop was earlier.
        rows = db.execute(
            r"""
            SELECT train_number, scheduled_arrival, actual_arrival,
                   scheduled_departure, actual_departure, arrival_reported, departure_reported
            FROM stops WHERE status='completed'
            AND regexp_extract(filename, '(\d{4}-\d{2}-\d{2})[.]parquet$', 1) < ?
            AND (actual_arrival IS NULL OR actual_departure IS NULL
                 OR actual_arrival <= actual_departure)
            ORDER BY train_number, start_date, seq
        """,
            [freeze],
        ).fetchall()
        legs = [defaultdict(list), defaultdict(list)]
        for train, sa, aa, sd, ad, ar, dr in rows:
            for group, sched, actual, reported in [(legs[0], sa, aa, ar), (legs[1], sd, ad, dr)]:
                if not (
                    reported
                    and sched
                    and actual
                    and start <= str(sched.date()) < end
                    and str(actual.date()) < freeze
                ):
                    continue
                seconds = (actual - sched).total_seconds()
                if seconds % 60 or not -3600 <= seconds <= 43200:
                    continue
                group[sched.date(), train].append(
                    (sched.hour * 60 + sched.minute, int(seconds / 60))
                )
        yield [{key: vals[0] for key, vals in g.items() if len(vals) == 1} for g in legs]


def pairs(legs):
    arrivals, departures = legs
    by_day = defaultdict(list)
    for (day, train), (minute, delay) in departures.items():
        by_day[day].append((train, minute, delay))
    for (day, incoming), (arrival, a) in arrivals.items():
        for outgoing, departure, b in by_day[day]:
            gap = departure - arrival
            if incoming != outgoing and 10 <= gap <= 120:
                yield day, (incoming, arrival, outgoing, departure), int(gap + b - a < REQUIRED)


def fit(legs):
    # Cross the two historical delay distributions to avoid fitting a separate
    # parameter from just a few same-day observations for each connection.
    groups = []
    for side in legs:
        history = defaultdict(list)
        for (_, train), (minute, delay) in side.items():
            history[train, minute].append(delay)
        groups.append(history)
    model = {}
    for _, key, _ in pairs(legs):
        if key in model:
            continue
        a, b = groups[0][key[:2]], groups[1][key[2:]]
        if min(len(a), len(b)) >= MIN_RUNS:
            margin = key[3] - key[1] - REQUIRED
            score = sum(x - y > margin for x in a for y in b) / (len(a) * len(b))
            model[key] = (score, len(a), len(b))
    return model


def calibrate(samples):
    """Weighted isotonic regression over ten fixed probability bins."""
    counts = [[0, 0] for _ in range(10)]
    for score, outcome in samples:
        cell = counts[min(int(score * 10), 9)]
        cell[0] += outcome
        cell[1] += 1
    blocks = []
    for i, (hits, n) in enumerate(counts):
        if not n:
            continue
        while blocks and blocks[-1][1] * n > hits * blocks[-1][2]:
            _, prev_hits, prev_n = blocks.pop()
            hits += prev_hits
            n += prev_n
        blocks.append((i, hits, n))
    if not blocks:
        raise ValueError("No eligible calibration pairs")
    return [
        next((hits / n for end, hits, n in blocks if end >= i), blocks[-1][1] / blocks[-1][2])
        for i in range(10)
    ]


def mapped(score, mapping):
    return mapping[min(int(score * 10), 9)]


def evaluate(rows):
    bins = defaultdict(list)
    daily = defaultdict(list)
    for day, outcome, pred, raw, simple, constant in rows:
        bins[min(9, int(pred * 10))].append((pred, outcome))
        daily[day].append((pred - outcome) ** 2 - (simple - outcome) ** 2)
    reliability = [
        {
            "n": len(group),
            "predicted": mean(p for p, y in group),
            "observed": mean(y for p, y in group),
        }
        for _, group in sorted(bins.items())
    ]
    rng = Random(42)
    days = [(sum(daily[d]), len(daily[d])) for d in sorted(daily)]
    deltas = []
    for _ in range(2000):
        sample = rng.choices(days, k=len(days))
        deltas.append(sum(s for s, n in sample) / sum(n for s, n in sample))
    deltas.sort()
    return {
        "n": len(rows),
        "days": len(days),
        "rate": mean(r[1] for r in rows),
        "brier": {
            name: mean((r[i] - r[1]) ** 2 for r in rows)
            for i, name in enumerate(["calibrated", "raw", "gapOnly", "constant"], 2)
        },
        "dayBootstrapDelta95": [deltas[49], deltas[1949]],
        "ece": sum(b["n"] * abs(b["predicted"] - b["observed"]) for b in reliability) / len(rows),
        "reliability": reliability,
        "weeklyBrier": [
            mean((r[2] - r[1]) ** 2 for r in rows if r[0] in week)
            for week in (sorted(daily)[:7], sorted(daily)[7:])
        ],
    }


def main(folder):
    train, calibration, test = load(folder)
    model = fit(train)
    events = [(k, y) for _, k, y in pairs(train) if k in model]
    constant = mean(y for k, y in events)
    gap = defaultdict(list)
    for k, y in events:
        gap[k[3] - k[1]].append(y)
    base = {g: mean(vals) for g, vals in gap.items()}
    cal = [(model[k][0], y) for _, k, y in pairs(calibration) if k in model]
    mapping = [round(p, 6) for p in calibrate(cal)]
    holdout = list(pairs(test))
    rows = []
    for day, k, y in holdout:
        if k in model:
            raw = model[k][0]
            rows.append((day, y, mapped(raw, mapping), raw, base[k[3] - k[1]], constant))
    if len({r[0] for r in rows}) != 14:
        raise ValueError("Incomplete test window")
    report = dict(
        model=MODEL,
        revision=REVISION,
        windows=WINDOWS,
        supportedSchedules=len(model),
        trainingPairs=len(events),
        calibrationPairs=len(cal),
        eligibleTestPairs=len(holdout),
        mapping=mapping,
        **evaluate(rows),
    )
    print(json.dumps(report, indent=2))
    if (
        report["dayBootstrapDelta95"][1] >= 0
        or report["brier"]["calibrated"] >= report["brier"]["raw"]
    ):
        raise ValueError("Validation failed, keeping existing artifact")
    (ROOT / "analysis/validation.json").write_text(json.dumps(report, indent=2) + "\n")
    scores = {
        "|".join(map(str, k)): [round(mapped(p, mapping), 6), na, nb]
        for k, (p, na, nb) in sorted(model.items())
    }
    (ROOT / "backend/shortfall.json").write_text(
        json.dumps(scores, sort_keys=True).replace("], ", "],\n") + "\n"
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
