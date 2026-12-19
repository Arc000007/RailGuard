"""Calibrated transfer shortfalls using the two services' paired history."""

import json
import re
from bisect import bisect_left
from functools import cache, lru_cache
from pathlib import Path
from zipfile import ZipFile

MODEL = "in-paired-20261201"
FIELDS = {
    "station",
    "incoming",
    "outgoing",
    "arrivalIST",
    "departureIST",
    "requiredMin",
}


@cache
def archive():
    return ZipFile(Path(__file__).with_name("india.zip"))


@cache
def metadata():
    data = json.loads(archive().read("metadata.json"))
    if data["model"] != MODEL:
        raise RuntimeError("Mismatched calibration release")
    return data


@lru_cache(maxsize=8)
def schedules(station: str):
    if station not in archive().NameToInfo:
        return {}
    return json.loads(archive().read(station))


def minute(value: str) -> int:
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError("Expected HH:MM")
    return int(value[:2]) * 60 + int(value[3:])


def shortfall(history: list[int], required: int) -> float:
    # Strict inequality: a transfer with exactly enough time succeeds.
    hits = bisect_left(history, required)
    return metadata()["mapping"][hits * 50 // len(history)]


def predict(request: dict) -> dict:
    if set(request) != FIELDS:
        raise ValueError("Invalid schedule fields")
    incoming, outgoing = request["incoming"], request["outgoing"]
    for train in (incoming, outgoing):
        if not re.fullmatch("[0-9]{5}", train):
            raise ValueError("Expected a five-digit train number")
    arrival, departure = minute(request["arrivalIST"]), minute(request["departureIST"])
    required = request["requiredMin"]
    station = request["station"]
    if (
        type(required) is not int
        or not 0 <= required <= 4320
        or incoming == outgoing
        or not re.fullmatch("[A-Z]{1,5}", station)
    ):
        raise ValueError("Invalid transfer")
    result = {
        "model": MODEL,
        "basis": "historicalCompletedServices",
        "shortfallProbability": None,
        "requiredMin": required,
    }
    if not 5 <= required <= 90:
        return dict(result, reason="UNSUPPORTED_ALLOWANCE")
    key = f"{incoming}|{arrival}|{outgoing}|{departure}"
    history = schedules(station).get(key)
    if not history:
        return dict(result, reason="UNSUPPORTED_SCHEDULE")
    return dict(
        result,
        shortfallProbability=shortfall(history, required),
        pairedObservations=len(history),
        sensitivity=[
            {"minutes": m, "probability": shortfall(history, m)} for m in range(5, 91)
        ],
    )


if __name__ == "__main__":
    import sys

    print(json.dumps(predict(json.load(sys.stdin)), indent=2))
