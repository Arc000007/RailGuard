"""Historical transfer-window estimates, independent of live journey state."""

import json
import re
from functools import cache
from pathlib import Path

MODEL = "ndls-16-20261201"
FIELDS = {"station", "incoming", "outgoing", "arrivalIST", "departureIST", "requiredMin"}


@cache
def schedules():
    return json.loads(Path(__file__).with_suffix(".json").read_text())


def minute(value: str) -> int:
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError("Expected HH:MM")
    return int(value[:2]) * 60 + int(value[3:])


def predict(request: dict) -> dict:
    if set(request) != FIELDS:
        raise ValueError("Invalid schedule fields")
    incoming, outgoing = request["incoming"], request["outgoing"]
    for train in (incoming, outgoing):
        if not re.fullmatch("[0-9]{5}", train):
            raise ValueError("Expected a five-digit train number")
    arrival, departure = minute(request["arrivalIST"]), minute(request["departureIST"])
    required = request["requiredMin"]
    if (
        type(required) is not int
        or not 0 <= required <= 4320
        or incoming == outgoing
        or not re.fullmatch("[A-Z]{1,5}", request["station"])
    ):
        raise ValueError("Invalid transfer")
    result = {"model": MODEL, "basis": "historicalCompletedServices", "shortfallProbability": None}
    if request["station"] != "NDLS" or required != 16:
        return dict(result, reason="UNSUPPORTED_CONTEXT")
    key = f"{incoming}|{arrival}|{outgoing}|{departure}"
    entry = schedules().get(key)
    if entry is None:
        return dict(result, reason="UNSUPPORTED_SCHEDULE")
    score, arrivals, departures = entry
    return dict(
        result,
        shortfallProbability=score,
        arrivalObservations=arrivals,
        departureObservations=departures,
    )


if __name__ == "__main__":
    import sys

    print(json.dumps(predict(json.load(sys.stdin)), indent=2))
