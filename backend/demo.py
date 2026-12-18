"""Replay the fictional New Delhi transfer without network access."""

from datetime import datetime, timedelta

from .monitor import Monitor, Update
from .risk import Estimate, Journey


def main():
    now = datetime.fromisoformat("2026-12-20T10:00:00+05:30")

    def estimate(minutes: int, observed: datetime) -> Estimate:
        return Estimate(now + timedelta(minutes=minutes), observed)

    monitor = Monitor(Journey(8, 5, 3), estimate(0, now), estimate(45, now), now)
    print("Simulation | New Delhi | transfer requires 16 minutes")
    print("Start", monitor.state.decision.status, monitor.state.decision.usable)
    for step, (leg, minutes) in enumerate(
        [("incoming", 15), ("incoming", 35), ("outgoing", 70)], start=1
    ):
        clock = now + timedelta(minutes=step)
        event = Update(str(step), monitor.state.version, leg, estimate(minutes, clock))
        code, state = monitor.update(monitor.token, event, clock)
        if code != 200 or state is None:
            raise RuntimeError(f"Replay step {step} failed with {code}")
        print(leg, state.decision.status, state.decision.usable, "minutes")
    print("Alerts:", ", ".join(monitor.state.alerts))


if __name__ == "__main__":
    main()
