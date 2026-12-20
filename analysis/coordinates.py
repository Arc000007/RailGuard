"""Extract approximate station locations from the directory used by analysis.stations."""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

import duckdb


def degrees(value, direction):
    found = re.fullmatch(
        r"""(\d+)°\s*(\d+)'\s*([\d.]+)" """.strip() + direction, (value or "").strip()
    )
    if found:
        d, m, s = map(float, found.groups())
        if m < 60 and s < 60:
            return d + m / 60 + s / 3600


def build(path):
    root = Path(__file__).resolve().parents[1]
    names = json.loads((root / "web/stations.json").read_text())
    coords = defaultdict(list)
    for uid, lat, lon in (
        duckdb.read_parquet(path).project("entity_uid,latitude,longitude").fetchall()
    ):
        code = uid.split(":")[1]
        if code not in names:
            continue
        y, x = degrees(lat, "N"), degrees(lon, "E")
        if y and x and 6 < y < 38 and 67 < x < 98:
            coords[code].append((y, x))
    result = {}
    for code, points in sorted(coords.items()):
        axes = list(zip(*points))
        if all(max(a) - min(a) < 0.05 for a in axes):
            result[code] = [round(median(a), 4) for a in axes]
    print(len(result), result.get("NDLS"), result.get("PUNE"))
    (root / "backend/locations.json").write_text(
        json.dumps(result, sort_keys=True, indent=1) + "\n"
    )


if __name__ == "__main__":
    build(sys.argv[1])
