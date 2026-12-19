"""Assess two browser-supplied NDLS stop summaries without fetching train data."""

from datetime import UTC, date, datetime, timedelta, timezone

from .risk import Estimate, Journey, evaluate, utc
from .shortfall import predict

IST = timezone(timedelta(hours=5, minutes=30))


def timestamp(value: int) -> datetime:
    if type(value) is not int or not 946684800 <= value <= 4102444800 or value % 60:
        raise ValueError("Expected whole-minute Unix seconds")
    return datetime.fromtimestamp(value, IST)


def assess(payload: dict, now: datetime | None = None) -> dict:
    now = utc(now or datetime.now(UTC))
    legs = payload["legs"]
    if not isinstance(legs, list) or len(legs) != 2:
        raise ValueError
    times, estimates = [], []
    for leg in legs:
        scheduled = timestamp(leg["scheduled"])
        if (
            leg["station"] != "NDLS"
            or not 0 <= (scheduled.date() - date.fromisoformat(leg["start"])).days <= 5
        ):
            raise ValueError("Invalid stop")
        times.append(scheduled)
        if leg["expected"] is None or not leg["observed"]:
            estimates.append(None)
            continue
        expected = timestamp(leg["expected"])
        if abs(expected - scheduled) > timedelta(days=1):
            raise ValueError("Invalid estimate")
        estimates.append(Estimate(expected, datetime.fromisoformat(leg["observed"])))

    if times[0].date() != times[1].date() or times[0] >= times[1]:
        raise ValueError("Select a later same-day departure")
    historical = predict(
        {
            "incoming": legs[0]["train"],
            "outgoing": legs[1]["train"],
            "station": "NDLS",
            "arrivalIST": times[0].strftime("%H:%M"),
            "departureIST": times[1].strftime("%H:%M"),
            "requiredMin": 16,
        }
    )
    decision = evaluate(Journey(8, 5, 3), *estimates, now)
    ended = (estimates[1].expected if estimates[1] else times[1]) <= now
    return {
        "historical": historical,
        "status": "UNKNOWN" if ended else decision.status,
        "usableMin": None if ended else decision.usable,
        "freshness": "past" if ended else decision.freshness,
        "ages": decision.ages,
    }
