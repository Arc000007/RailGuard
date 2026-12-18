"""Single-process journey monitor for replay and contract tests."""

from dataclasses import dataclass, replace
from datetime import datetime
from secrets import compare_digest, token_urlsafe
from threading import Lock

from .risk import Decision, Estimate, Journey, Status, evaluate, utc

RISK = {Status.TIGHT, Status.LIKELY_TO_MISS}


@dataclass(frozen=True)
class Update:
    event_id: str
    version: int
    leg: str
    estimate: Estimate


@dataclass(frozen=True)
class State:
    incoming: Estimate | None
    outgoing: Estimate | None
    decision: Decision
    version: int = 1
    alerts: tuple[str, ...] = ()
    open_risk: bool = False
    retry: bool = False


def transition(state: State, decision: Decision, *, initial=False) -> State:
    status = decision.status
    alert = None
    open_risk = state.open_risk
    if status in RISK and (initial or status != state.decision.status):
        alert = status.value
        open_risk = True
    elif status == Status.UNKNOWN:
        if not initial and status != state.decision.status:
            alert = "UNKNOWN"
    elif status not in RISK and open_risk and decision.freshness != "provisional":
        alert = "RECOVERED"
        open_risk = False
    alerts = state.alerts + (alert,) if alert else state.alerts
    return replace(state, decision=decision, alerts=alerts, open_risk=open_risk)


class Monitor:
    def __init__(self, journey: Journey, incoming: Estimate | None,
                 outgoing: Estimate | None, now: datetime):
        self.journey = journey
        self.token = token_urlsafe()
        decision = evaluate(journey, incoming, outgoing, now)
        self.state = transition(State(incoming, outgoing, decision), decision, initial=True)
        self._lock = Lock()
        self._receipts: dict[str, tuple[Update, State]] = {}

    def update(self, token: str, event: Update, now: datetime,
               *, replay=False) -> tuple[int, State | None]:
        # The public entry point never accepts replay controls.
        if replay or not compare_digest(token.encode(), self.token.encode()):
            return 403, None
        if not event.event_id or event.leg not in ("incoming", "outgoing"):
            return 422, None
        with self._lock:
            receipt = self._receipts.get(event.event_id)
            if receipt:
                return (200, receipt[1]) if receipt[0] == event else (409, None)
            if event.version != self.state.version:
                return 409, None
            current = getattr(self.state, event.leg)
            if current and utc(event.estimate.observed) == utc(current.observed):
                if current != event.estimate:
                    return 409, None
            if current is None or utc(event.estimate.observed) > utc(current.observed):
                candidate = replace(self.state, **{event.leg: event.estimate}, retry=False)
                try:
                    self._commit(candidate, now)
                except ValueError:
                    return 422, None
            self._receipts[event.event_id] = (event, self.state)
            return 200, self.state

    def check(self, now: datetime, *, provider_failed=False) -> State:
        with self._lock:
            self._commit(replace(self.state, retry=provider_failed), now)
            return self.state

    def _commit(self, candidate: State, now: datetime) -> None:
        decision = evaluate(self.journey, candidate.incoming, candidate.outgoing, now)
        result = transition(candidate, decision)
        if result != self.state:
            self.state = replace(result, version=self.state.version + 1)
