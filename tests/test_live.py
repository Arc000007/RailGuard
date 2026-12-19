from datetime import datetime, timedelta
from unittest import TestCase

from backend.live import assess


class LiveTransfer(TestCase):
    def setUp(self):
        self.now = datetime.fromisoformat("2026-12-19T16:55:00+05:30")
        self.arrival = {
            "train": "11842",
            "start": "2026-12-19",
            "station": "NDLS",
            "scheduled": 1797683700,
            "expected": 1797684840,
            "observed": "2026-12-19T16:43:00+05:30",
        }
        self.departure = {
            "train": "12045",
            "start": "2026-12-19",
            "station": "NDLS",
            "scheduled": 1797687900,
            "expected": 1797687900,
            "observed": "2026-12-19T16:54:00+05:30",
        }
        self.payload = {"legs": [self.arrival, self.departure]}

    def test_delay_only_changes_live_margin(self):
        before = assess(self.payload, self.now)
        self.assertEqual(before["usableMin"], 35)
        self.assertEqual(before["historical"]["shortfallProbability"], 0.281224)
        self.arrival["expected"] += 45 * 60
        after = assess(self.payload, self.now)
        self.assertEqual(after["usableMin"], -10)
        self.assertEqual(after["historical"], before["historical"])

    def test_age_boundaries(self):
        for elapsed, expected in [(3, "provisional"), (18, "stale"), (141, "past")]:
            result = assess(self.payload, self.now + timedelta(minutes=elapsed))
            self.assertEqual(result["freshness"], expected)
            if elapsed >= 18:
                self.assertIsNone(result["usableMin"])

    def test_timetable_only(self):
        self.departure.update(expected=None, observed=None)
        result = assess(self.payload, self.now)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertIsNone(result["usableMin"])
        self.assertEqual(result["historical"]["shortfallProbability"], 0.281224)

    def test_unmatched_pair(self):
        self.departure["train"] = "99999"
        result = assess(self.payload, self.now)
        self.assertIsNone(result["historical"]["shortfallProbability"])
        self.assertEqual(result["usableMin"], 35)

    def test_invalid_stop_or_time(self):
        for patch in [
            {"observed": "2026-12-19T16:56:00+05:30"},
            {"station": "DLI"},
            {"expected": True},
            {"start": "2026-12-20"},
            {"scheduled": 1797687900},
        ]:
            with self.assertRaises(ValueError):
                assess({"legs": [self.arrival | patch, self.departure]}, self.now)
