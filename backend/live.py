"""Assess two browser-supplied interchange stop summaries without fetching train data."""

import re
from datetime import UTC, date, datetime, timedelta, timezone

from .risk import (
    WATCH_MIN,
    Estimate,
    Journey,
    Service,
    age,
    evaluate,
    later_service,
    utc,
)
from .shortfall import predict


def allowances(payload: dict) -> Journey:
    values = payload.get("allowances", [8, 5, 3])
    if (
        not isinstance(values, list)
        or len(values) != 3
        or any(type(m) is not int or not 0 <= m <= 1440 for m in values)
    ):
        raise ValueError("Invalid allowances")
    return Journey(*values)


IST = timezone(timedelta(hours=5, minutes=30))


def timestamp(value: int) -> datetime:
    if type(value) is not int or not 946684800 <= value <= 4102444800 or value % 60:
        raise ValueError("Expected whole-minute Unix seconds")
    return datetime.fromtimestamp(value, IST)


def parse_leg(leg: dict) -> tuple[datetime, Estimate | None]:
    if not re.fullmatch(r"[0-9]{5}", leg["train"]):
        raise ValueError("Invalid train number")
    scheduled = timestamp(leg["scheduled"])
    if (
        not re.fullmatch("[A-Z]{1,5}", leg["station"])
        or not 0 <= (scheduled.date() - date.fromisoformat(leg["start"])).days <= 5
    ):
        raise ValueError("Invalid stop")
    if leg["expected"] is None or not leg["observed"]:
        return scheduled, None
    expected = timestamp(leg["expected"])
    if abs(expected - scheduled) > timedelta(days=1):
        raise ValueError("Invalid estimate")
    return scheduled, Estimate(expected, datetime.fromisoformat(leg["observed"]))


def pair(payload: dict):
    legs = payload["legs"]
    if not isinstance(legs, list) or len(legs) != 2:
        raise ValueError
    times, estimates = [], []
    for leg in legs:
        scheduled, report = parse_leg(leg)
        times.append(scheduled)
        estimates.append(report)
    if (
        legs[0]["station"] != legs[1]["station"]
        or legs[0]["train"] == legs[1]["train"]
        or not timedelta(0) < times[1] - times[0] <= timedelta(days=1)
    ):
        raise ValueError("Select a departure within 24 hours at the same station")
    return legs, times, estimates


def baseline(legs: list, times: list, transfer: Journey) -> dict:
    if times[0].date() != times[1].date():
        return {"shortfallProbability": None, "reason": "OVERNIGHT"}
    return predict(
        {
            "incoming": legs[0]["train"],
            "outgoing": legs[1]["train"],
            "station": legs[0]["station"],
            "arrivalIST": times[0].strftime("%H:%M"),
            "departureIST": times[1].strftime("%H:%M"),
            "requiredMin": transfer.required,
        }
    )


def assess(payload: dict, now: datetime | None = None) -> dict:
    now = utc(now or datetime.now(UTC))
    legs, times, estimates = pair(payload)
    transfer = allowances(payload)
    historical = baseline(legs, times, transfer)
    decision = evaluate(transfer, *estimates, now)
    ended = (
        legs[1].get("departed", False)
        or (estimates[1].expected if estimates[1] else times[1]) <= now
    )
    return {
        "historical": historical,
        "status": "UNKNOWN" if ended else decision.status,
        "usableMin": None if ended else decision.usable,
        "freshness": "past" if ended else decision.freshness,
        "ages": decision.ages,
    }


def recommendations(payload: dict, now: datetime | None = None) -> dict:
    """Re-evaluate a browser snapshot without any provider calls."""
    now = utc(now or datetime.now(UTC))
    legs, times, (incoming, outgoing) = pair(payload)
    transfer = allowances(payload)
    station = legs[1]["station"]
    destination = payload["destination"]
    candidates = payload["candidates"]
    if (
        not re.fullmatch("[A-Z]{1,5}", destination)
        or destination == station
        or not isinstance(legs[1]["destinations"], list)
        or destination not in legs[1]["destinations"]
        or not isinstance(candidates, list)
        or len(candidates) > 200
    ):
        raise ValueError("Invalid route")
    scheduled_reference = outgoing is None or age(outgoing, now) >= 30
    reference = times[1] if scheduled_reference else outgoing.expected
    original = Service(legs[1]["train"], station, destination, reference)
    options = []
    seen = set()
    for item in candidates:
        scheduled, report = parse_leg(item)
        code = item["train"]
        if code == legs[0]["train"] or (code, scheduled) in seen:
            continue
        decision = evaluate(transfer, incoming, report, now)
        current = report is not None and decision.ages[1] < 30
        departure = report.expected if current else scheduled
        train = Service(
            code,
            item["station"],
            item["destination"],
            departure,
            cancelled=item.get("cancelled", False),
        )
        if not later_service(train, original, now):
            continue
        if decision.usable is not None and decision.usable < WATCH_MIN:
            continue
        probability = None
        if scheduled.date() == times[0].date():
            probability = baseline([legs[0], item], [times[0], scheduled], transfer)[
                "shortfallProbability"
            ]
        seen.add((code, scheduled))
        options.append(
            {
                "train": code,
                "scheduled": item["scheduled"],
                "departure": int(departure.timestamp()),
                "live": current,
                "age": decision.ages[1],
                "usableMin": decision.usable,
                "provisional": decision.freshness == "provisional",
                "probability": probability,
            }
        )
    options.sort(key=lambda o: (o["departure"], o["train"]))
    return {
        "options": options,
        "reference": int(reference.timestamp()),
        "scheduledReference": scheduled_reference,
    }
