"""Transfer calculations. Every decision uses the caller's clock."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

MINUTE = timedelta(minutes=1)
WATCH_MIN = 15


class Status(StrEnum):
    UNKNOWN = "UNKNOWN"
    LIKELY_TO_MISS = "LIKELY_TO_MISS"
    TIGHT = "TIGHT"
    WATCH = "WATCH"
    COMFORTABLE = "COMFORTABLE"


def utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("Timestamp needs a UTC offset")
    return value.astimezone(UTC)


@dataclass(frozen=True)
class Estimate:
    expected: datetime
    observed: datetime

    def __post_init__(self):
        if utc(self.expected).second or self.expected.microsecond:
            raise ValueError("Use whole minutes for train times")
        utc(self.observed)


@dataclass(frozen=True)
class Journey:
    walk: int
    personal: int
    boarding: int

    def __post_init__(self):
        for minutes in (self.walk, self.personal, self.boarding):
            if type(minutes) is not int or minutes < 0:
                raise ValueError("Allowances must be nonnegative whole minutes")

    @property
    def required(self) -> int:
        return self.walk + self.personal + self.boarding


@dataclass(frozen=True)
class Decision:
    status: Status
    available: int | None
    required: int
    usable: int | None
    ages: tuple[int | None, int | None]
    freshness: str


def age(estimate: Estimate | None, now: datetime) -> int | None:
    if estimate is None:
        return None
    minutes = (now - utc(estimate.observed)) // MINUTE
    if minutes < 0:
        raise ValueError("Observation is in the future")
    return minutes


def evaluate(journey: Journey, incoming: Estimate | None,
             outgoing: Estimate | None, now: datetime) -> Decision:
    now = utc(now)
    ages = age(incoming, now), age(outgoing, now)
    if incoming is None or outgoing is None:
        return Decision(Status.UNKNOWN, None, journey.required, None, ages, "missing")

    oldest = max(a for a in ages if a is not None)
    if oldest >= 30:
        return Decision(Status.UNKNOWN, None, journey.required, None, ages, "stale")

    freshness = "provisional" if oldest >= 15 else "aging" if oldest >= 5 else "recent"
    available = (utc(outgoing.expected) - utc(incoming.expected)) // MINUTE
    usable = available - journey.required
    if usable < 0:
        status = Status.LIKELY_TO_MISS
    elif usable < WATCH_MIN:
        status = Status.TIGHT
    elif usable < 30:
        status = Status.WATCH
    else:
        status = Status.COMFORTABLE
    return Decision(status, available, journey.required, usable, ages, freshness)


@dataclass(frozen=True)
class Service:
    code: str
    origin: str
    destination: str
    departure: datetime
    cancelled: bool = False
    verified: bool = False


def later_service(train: Service, original: Service, now: datetime) -> bool:
    """Match the route and the 24-hour window before assessing transfer time."""
    start = utc(original.departure)
    return (not train.cancelled and train.code != original.code
            and (train.origin, train.destination) == (original.origin, original.destination)
            and max(utc(now), start) < utc(train.departure) <= start + timedelta(days=1))


def alternatives(services: list[Service], original: Service, decision: Decision,
                 now: datetime) -> list[tuple[Service, int | None]]:
    """Original departure must match the outgoing estimate used for the decision."""
    now = utc(now)
    start = utc(original.departure)
    options = []
    for train in services:
        departure = utc(train.departure)
        if not later_service(train, original, now):
            continue
        margin = decision.usable
        if margin is not None:
            margin += (departure - start) // MINUTE
            if margin < WATCH_MIN:
                continue
        options.append((train, margin))
    return sorted(options, key=lambda item: (utc(item[0].departure), item[0].code))
