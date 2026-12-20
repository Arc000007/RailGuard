"""Opt-in forecast snapshots. Visibility never changes a railway probability."""

import json
import math
import re
from datetime import datetime
from functools import cache, lru_cache
from http.client import HTTPException
from pathlib import Path
from time import sleep, time
from urllib.parse import urlencode
from urllib.request import urlopen

from .live import assess, timestamp
from .risk import utc

FIELDS = (
    "visibility",
    "weather_code",
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "precipitation",
)


@cache
def locations():
    return json.loads(Path(__file__).with_name("locations.json").read_text())


def visibility_band(metres, code):
    if metres is None:
        return "Unknown"
    if metres < 200:
        return "Very low visibility"
    if metres < 1000:
        return "Low visibility"
    if code in (45, 48):
        return "Fog forecast"
    return "No visibility flag"


@lru_cache(maxsize=64)
def forecast(points, bucket):
    params = {
        "hourly": ",".join(FIELDS),
        "forecast_days": 7,
        "past_days": 1,
        "timeformat": "unixtime",
        "timezone": "GMT",
    }
    for axis, key in enumerate(("latitude", "longitude")):
        params[key] = ",".join(str(p[axis]) for p in points)
    url = "https://api.open-meteo.com/v1/forecast?" + urlencode(params)
    for attempt in range(2):
        try:
            with urlopen(url, timeout=4) as response:
                data = json.loads(response.read(1000000))
            return int(time()), data if isinstance(data, list) else [data]
        except (OSError, HTTPException) as exc:
            if attempt or getattr(exc, "code", 500) < 500:
                raise
            sleep(0.25)


def sample(data, target):
    hourly = data["hourly"]
    i = min(range(len(hourly["time"])), key=lambda j: abs(hourly["time"][j] - target))
    at = hourly["time"][i]
    if abs(at - target) > 1800 or data["hourly_units"]["visibility"] != "m":
        return None
    values = {}
    for field in FIELDS:
        series = hourly.get(field) or []
        value = series[i] if i < len(series) else None
        values[field] = (
            value if type(value) in (int, float) and math.isfinite(value) else None
        )
    if values["visibility"] is None or values["visibility"] < 0:
        return None
    return dict(
        values,
        at=at,
        band=visibility_band(values["visibility"], values["weather_code"]),
    )


def weather(payload):
    route = payload["route"]
    if not isinstance(route, list) or not 1 <= len(route) <= 6:
        raise ValueError
    valid = []
    rows = []
    for stop in route:
        code = stop["station"]
        if not re.fullmatch("[A-Z]{1,5}", code):
            raise ValueError
        timestamp(stop["at"])
        row = {"station": code, "target": stop["at"], "forecast": None}
        rows.append(row)
        if code in locations():
            valid.append(row)
    fetched = None
    if valid:
        try:
            fetched, batch = forecast(
                tuple(tuple(locations()[r["station"]]) for r in valid),
                int(time()) // 900,
            )
            if len(batch) == len(valid):
                for row, data in zip(valid, batch, strict=True):
                    row["forecast"] = sample(data, row["target"])
        except (
            OSError,
            HTTPException,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            OverflowError,
        ):
            pass
    return {"fetched": fetched, "stops": rows}


def simulate(payload):
    incoming, outgoing, minutes, visibility = (
        payload[k] for k in ("incoming", "outgoing", "minutes", "visibility")
    )
    for value, low, high in (
        (incoming, 0, 120),
        (outgoing, 0, 120),
        (minutes, 5, 90),
        (visibility, 0, 5000),
    ):
        if type(value) is not int or not low <= value <= high:
            raise ValueError
    # Fixed scenario clock and historical timetable, with fictional delays.
    now = utc(datetime.fromisoformat("2026-12-19T17:00:00+05:30"))

    def leg(train, scheduled, delay):
        return {
            "station": "NDLS",
            "start": "2026-12-19",
            "train": train,
            "scheduled": scheduled,
            "expected": scheduled + delay * 60,
            "observed": now.isoformat(),
        }

    arrival = leg("11842", 1797683700, incoming)

    def score(train, scheduled, delay):
        result = assess(
            {
                "legs": [arrival, leg(train, scheduled, delay)],
                "allowances": [minutes, 0, 0],
            },
            now,
        )
        return {
            "train": train,
            "status": result["status"],
            "margin": result["usableMin"],
            "probability": result["historical"]["shortfallProbability"],
        }

    return {
        "band": visibility_band(visibility, None),
        "current": score("12045", 1797687900, outgoing),
        "options": [
            score(train, t, 0)
            for train, t in (("12260", 1797689700), ("12560", 1797690900))
            if t > 1797687900 + outgoing * 60
            and (t - arrival["expected"]) // 60 - minutes >= 15
        ],
    }
