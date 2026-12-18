from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from backend.monitor import Monitor, Update
from backend.risk import Estimate, Journey, Service, alternatives, evaluate

NOW = datetime.fromisoformat("2026-12-20T10:00:00+05:30")
TRIP = Journey(8, 5, 3)


def at(minutes):
    return NOW + timedelta(minutes=minutes)


def estimate(minutes, age=0):
    return Estimate(at(minutes), at(-age))


class Connections(TestCase):
    def setUp(self):
        self.monitor = Monitor(TRIP, estimate(0, 2), estimate(45, 4), NOW)
        self.event = Update("fog", 1, "incoming", estimate(35))

    def apply(self, event, now=NOW):
        code, state = self.monitor.update(self.monitor.token, event, now)
        self.assertEqual(code, 200)
        return state

    def test_t01_original_connection(self):
        state = self.monitor.state
        self.assertEqual(state.alerts, ())
        self.assertEqual(state.decision.available, 45)
        self.assertEqual(state.decision.usable, 29)
        self.assertEqual(state.decision.status, "WATCH")

    def test_t02_tight(self):
        state = self.apply(replace(self.event, estimate=estimate(15)))
        self.assertEqual(state.decision.usable, 14)
        self.assertEqual(state.alerts, ("TIGHT",))

    def test_t03_escalation(self):
        self.apply(Update("first", 1, "incoming", estimate(15, 1)))
        state = self.apply(replace(self.event, version=2))
        self.assertEqual(state.decision.usable, -6)
        self.assertEqual(state.alerts, ("TIGHT", "LIKELY_TO_MISS"))

    def test_t04_recovery(self):
        self.apply(self.event)
        state = self.apply(Update("late", 2, "outgoing", estimate(70)))
        self.assertEqual(state.decision.usable, 19)
        self.assertEqual(state.decision.status, "WATCH")
        self.assertEqual(state.alerts, ("LIKELY_TO_MISS", "RECOVERED"))
        self.assertEqual(self.monitor.check(at(1)).alerts, state.alerts)

    def test_t05_thresholds(self):
        for margin, status in [(-1, "LIKELY_TO_MISS"), (0, "TIGHT"), (14, "TIGHT"),
                               (15, "WATCH"), (29, "WATCH"), (30, "COMFORTABLE")]:
            with self.subTest(margin=margin):
                result = evaluate(TRIP, estimate(0), estimate(16 + margin), NOW)
                self.assertEqual(result.status, status)
                self.assertEqual(result.usable, margin)

    def test_t06_freshness(self):
        for age, label in [(4, "recent"), (5, "aging"), (14, "aging"),
                           (15, "provisional"), (29, "provisional"), (30, "stale")]:
            for a, b in [(age, 0), (0, age)]:
                result = evaluate(TRIP, estimate(0, a), estimate(45, b), NOW)
                self.assertEqual(result.ages, (a, b))
                self.assertEqual(result.freshness, label)
                self.assertEqual(result.usable, None if age >= 30 else 29)
        for a, b in [(None, estimate(45)), (estimate(0), None), (None, None)]:
            result = evaluate(TRIP, a, b, NOW)
            self.assertEqual(result.status, "UNKNOWN")
            self.assertIsNone(result.usable)

    def test_t07_midnight(self):
        result = evaluate(TRIP, estimate(835), Estimate(at(875).astimezone(UTC), NOW), NOW)
        self.assertEqual((result.available, result.usable), (40, 24))

    def test_t08_duplicate_and_late_update(self):
        state = self.apply(self.event)
        self.assertEqual(self.apply(self.event), state)
        self.apply(Update("old", 2, "incoming", estimate(0, 1)))
        self.assertEqual(self.monitor.state, state)
        self.assertEqual(state.alerts, ("LIKELY_TO_MISS",))

    def test_t09_competing_writes(self):
        events = [self.event, Update("delay", 1, "outgoing", estimate(70))]
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda e: self.monitor.update(self.monitor.token, e, NOW), events))
        self.assertEqual(sorted(code for code, _ in results), [200, 409])
        self.assertEqual(self.monitor.state.version, 2)

    def test_t10_backups(self):
        decision = self.apply(self.event).decision
        original = Service("A", "NDLS", "JP", at(45))
        early = replace(original, code="B", departure=at(65))
        later = replace(original, code="C", departure=at(90))
        options = [early, later, replace(later, destination="X"), replace(later, origin="Y"),
                   replace(later, code="A"), replace(later, departure=at(1500))]
        self.assertEqual(alternatives(options, original, decision, NOW), [(later, 39)])
        self.assertFalse(alternatives([early, replace(later, cancelled=True)], original, decision, NOW))
        unknown = self.monitor.check(at(30)).decision
        self.assertEqual(alternatives([later, early], original, unknown, at(30)),
                         [(early, None), (later, None)])

    def test_t11_timeout(self):
        previous = self.apply(self.event)
        state = self.monitor.check(at(30), provider_failed=True)
        self.assertEqual(state.incoming, previous.incoming)
        self.assertTrue(state.retry)
        self.assertEqual(state.alerts, ("LIKELY_TO_MISS", "UNKNOWN"))
        self.assertFalse(self.monitor.check(at(31)).retry)

    def test_t12_access(self):
        before = self.monitor.state
        for token, replay in [("wrong", False), (self.monitor.token, True)]:
            self.assertEqual(self.monitor.update(token, self.event, NOW, replay=replay), (403, None))
            self.assertEqual(self.monitor.state, before)

    def test_provisional_result_cannot_close_open_risk(self):
        self.apply(self.event)
        self.monitor.check(at(30))
        state = self.apply(Update("late", 3, "outgoing", Estimate(at(70), at(30))), at(30))
        state = self.apply(Update("old", state.version, "incoming", Estimate(at(35), at(15))), at(30))
        self.assertTrue(state.open_risk)
        self.assertNotIn("RECOVERED", state.alerts)
        state = self.apply(Update("new", state.version, "incoming", Estimate(at(35), at(30))), at(30))
        self.assertEqual(state.alerts[-1], "RECOVERED")

    def test_invalid_inputs(self):
        for value in [-1, True, 1.5]:
            with self.assertRaises(ValueError):
                Journey(value, 0, 0)
        for time in [NOW.replace(tzinfo=None), NOW.replace(second=30)]:
            with self.assertRaises(ValueError):
                Estimate(time, NOW)
        with self.assertRaises(ValueError):
            evaluate(TRIP, estimate(0, -1), None, NOW)

    def test_reused_id_with_different_body(self):
        self.apply(self.event)
        code, _ = self.monitor.update(self.monitor.token, replace(self.event, estimate=estimate(5)), NOW)
        self.assertEqual(code, 409)
