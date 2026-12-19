"""Build station-specific transfer distributions from the pinned NTES snapshot."""

import hashlib
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from analysis.fetch_history import DAYS, REVISION
from analysis.train import ROOT, WINDOWS

MIN_RUNS = 15
MODEL = "in-paired-20261201"
MINUTES = (5, 10, 16, 20, 30, 45, 60, 90)


def prepare(folder):
    import duckdb

    files = [str(folder / f"{day}.parquet") for day in DAYS]
    digest = hashlib.sha256()
    for file in files:
        digest.update(Path(file).read_bytes())
    if (
        digest.hexdigest()
        != "e4a5865d57057c81a0813ecebc07d04f6b1f508fecdcfe9570ad4beb8687f2c8"
    ):
        raise ValueError("Archive mismatch")
    db = duckdb.connect()
    db.execute("SET TimeZone='Asia/Kolkata'; SET threads=4; SET memory_limit='3GB'")
    db.read_parquet(files, filename=True).create_view("source")
    db.execute(r"""
    CREATE TEMP TABLE stops AS
    SELECT station_code station, train_number train, scheduled_arrival::timestamp sa, scheduled_departure::timestamp sd,
           IF(arrival_reported, actual_arrival,NULL)::timestamp aa, IF(departure_reported,actual_departure,NULL)::timestamp ad,
           regexp_extract(filename, '(\d{4}-\d{2}-\d{2})[.]parquet$',1)::date finished
    FROM source WHERE status='completed' AND regexp_full_match(station_code,'[A-Z]{1,5}')
          AND regexp_full_match(train_number,'[0-9]{5}')
          AND (actual_arrival IS NULL OR actual_departure IS NULL OR actual_arrival <= actual_departure)
    """)
    for part, (start, end, freeze) in enumerate(WINDOWS):
        for side in ["a", "d"]:
            db.execute(
                f"""
            CREATE OR REPLACE TEMP TABLE leg_{side} AS
            SELECT station,train,s{side} planned, a{side} actual,
                   hour(planned)*60+minute(planned) AS mins, epoch(planned)::bigint // 7200 AS bucket
            FROM stops
            WHERE finished < ?::date AND planned::date >= ?::date AND planned::date < ?::date
              AND actual::date < ?::date AND second(planned)=0 AND second(actual)=0
              AND date_diff('minute',planned,actual) BETWEEN -60 AND 720
            QUALIFY count(*) OVER (PARTITION BY station,train,planned::date)=1
            """,
                [freeze, start, end, freeze],
            )
        db.execute(f"""
            CREATE TEMP TABLE pairs{part} AS
            SELECT a.station,a.train inbound,b.train outbound,a.mins arrival,b.mins departure,
                   a.planned::date AS service_day,
                   date_diff('minute',a.planned,b.planned)::smallint gap,
                   date_diff('minute',a.actual,b.actual)::smallint actual_gap
            FROM (SELECT *, unnest([bucket,bucket+1]) target FROM leg_a) a JOIN leg_d b ON a.station=b.station AND a.target=b.bucket
             AND a.train<>b.train
            WHERE date_diff('minute',a.planned,b.planned) BETWEEN 10 AND 120
        """)
        print(
            part,
            db.sql(
                f"select count(*), count(distinct station) from pairs{part}"
            ).fetchall(),
            flush=True,
        )
    db.execute(f"""
        CREATE TEMP TABLE model AS
        SELECT station,inbound,arrival,outbound,departure,gap,list(actual_gap ORDER BY actual_gap) AS history
        FROM pairs0 GROUP BY ALL HAVING count(*) >= {MIN_RUNS}
    """)
    print(
        db.sql(
            "select count(*),count(distinct station),sum(len(history)) from model"
        ).fetchall(),
        flush=True,
    )
    return db


def isotonic(counts):
    """Pool adjacent bins until the observed rate is nondecreasing."""
    blocks = []
    for index, (hits, total) in enumerate(counts):
        if not total:
            continue
        while blocks and blocks[-1][1] * total > hits * blocks[-1][2]:
            _, prev_hits, prev_total = blocks.pop()
            hits += prev_hits
            total += prev_total
        blocks.append((index, hits, total))
    if not blocks:
        raise ValueError("No calibration observations")
    return [
        round(
            next(
                (h / n for end, h, n in blocks if end >= i),
                blocks[-1][1] / blocks[-1][2],
            ),
            6,
        )
        for i in range(len(counts))
    ]


def validate(db):
    for i in (1, 2):
        db.execute(f"""CREATE TEMP TABLE sample{i} AS
        SELECT m.station, m.gap, m.arrival>m.departure overnight, p.service_day,
          p.actual_gap, m.id
        FROM pairs{i} p JOIN indexed m USING(station,inbound,arrival,outbound,departure,gap)""")
    results = {}
    counts = [[0, 0] for _ in range(51)]
    for minutes in MINUTES:
        db.execute(f"""CREATE OR REPLACE TEMP TABLE score AS
          WITH a AS (SELECT id, gap, len(history) n,
             len(list_filter(history, lambda x: x < {minutes})) hits FROM indexed)
          SELECT id, hits/n AS raw, (hits*50)//n AS bin,
          sum(hits) OVER(PARTITION BY gap)/sum(n) OVER(PARTITION BY gap) AS simple FROM a""")
        for b, h, n in db.execute(
            """SELECT bin,count(*) FILTER(WHERE actual_gap<?),count(*)
               FROM sample1 JOIN score USING(id) GROUP BY bin""",
            [minutes],
        ).fetchall():
            counts[b][0] += h
            counts[b][1] += n
        db.execute(f"CREATE TEMP TABLE score{minutes} AS FROM score")
    mapping = isotonic(counts)
    db.execute(
        "CREATE TEMP TABLE mapping AS SELECT unnest(range(51)) bin, unnest(?) prediction",
        [mapping],
    )
    for minutes in MINUTES:
        rows = db.execute(f"""
          WITH predictions AS (SELECT (actual_gap<{minutes})::int AS y, raw, prediction, simple,
             service_day,overnight FROM sample2 JOIN score{minutes} USING(id) JOIN mapping USING(bin))
          SELECT service_day,overnight, floor(prediction*10)::int, count(*), sum(y),
             sum(prediction),sum((prediction-y)^2),sum((raw-y)^2),sum((simple-y)^2)
          FROM predictions GROUP BY ALL ORDER BY ALL""").fetchall()
        results[minutes] = metrics(rows)
        print(minutes, results[minutes]["brier"], flush=True)

    def count(query):
        return db.execute(query).fetchone()[0]

    report = {
        "model": MODEL,
        "revision": REVISION,
        "windows": WINDOWS,
        "minRuns": MIN_RUNS,
        "stations": count("select count(distinct station) from model"),
        "schedules": count("select count(*) from model"),
        "trainingPairs": count("select sum(len(history)) from model"),
        "calibrationPairs": count("select count(*) from sample1"),
        "testStations": count("select count(distinct station) from sample2"),
        "testedSchedules": count("select count(distinct id) from sample2"),
        "testPairs": count("select count(*) from sample2"),
        "eligibleTestPairs": count("select count(*) from pairs2"),
        "testDays": count("select count(distinct service_day) from sample2"),
        "mapping": mapping,
        "minutes": results,
    }
    return report


def metrics(rows):
    n = sum(r[3] for r in rows)

    def mean(i):
        return round(sum(r[i] for r in rows) / n, 7)

    reliability = []
    for b in sorted({r[2] for r in rows}):
        group = [r for r in rows if r[2] == b]
        size = sum(r[3] for r in group)
        reliability.append(
            {
                "n": size,
                "predicted": round(sum(r[5] for r in group) / size, 6),
                "observed": round(sum(r[4] for r in group) / size, 6),
            }
        )
    overnight = [r for r in rows if r[1]]
    night_n = sum(r[3] for r in overnight)
    return {
        "rate": mean(4),
        "brier": {"calibrated": mean(6), "raw": mean(7), "gapOnly": mean(8)},
        "ece": round(
            sum(b["n"] * abs(b["predicted"] - b["observed"]) for b in reliability) / n,
            7,
        ),
        "overnight": {
            "n": night_n,
            "brier": round(sum(r[6] for r in overnight) / night_n, 7),
        },
        "reliability": reliability,
    }


def release(db):
    db.execute(
        "CREATE TEMP TABLE indexed AS SELECT row_number() over() id,* FROM model"
    )
    report = validate(db)
    print(
        {k: v for k, v in report.items() if k not in ("minutes", "mapping")}, flush=True
    )
    if report["testDays"] != 14 or any(
        r["brier"]["calibrated"] >= r["brier"]["gapOnly"]
        for r in report["minutes"].values()
    ):
        raise ValueError("Check coverage or baseline regression")
    path = ROOT / "backend/india.zip"
    with ZipFile(path.with_suffix(".tmp"), "w") as z:

        def write(key, value):
            z.writestr(
                ZipInfo(key),
                json.dumps(value, separators=(",", ":")),
                compress_type=ZIP_DEFLATED,
            )

        write(
            "metadata.json",
            {
                "model": MODEL,
                "mapping": report["mapping"],
                "stations": report["stations"],
            },
        )
        rows = db.execute(
            "select station,inbound,arrival,outbound,departure,history from model order by 1,2,3,4,5"
        )
        current = None
        station_rows = {}
        while batch := rows.fetchmany(5000):
            for station, incoming, a, outgoing, b, history in batch:
                if station != current:
                    if current:
                        write(current, station_rows)
                    current = station
                    station_rows = {}
                station_rows[f"{incoming}|{a}|{outgoing}|{b}"] = history
        write(current, station_rows)
    path.with_suffix(".tmp").replace(path)
    report["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (ROOT / "analysis/national-validation.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )


if __name__ == "__main__":
    release(prepare(Path(sys.argv[1])))
