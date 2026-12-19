from datetime import datetime, timedelta
from unittest import TestCase

from backend.live import assess, recommendations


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
        self.assertEqual(before["historical"]["shortfallProbability"], 0.325734)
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
        self.assertEqual(result["historical"]["shortfallProbability"], 0.325734)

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

    def later(self, *services, elapsed=0):
        self.departure["destinations"] = ["CDG"]
        return recommendations(
            {**self.payload, "destination": "CDG", "candidates": list(services)},
            self.now + timedelta(minutes=elapsed),
        )["options"]

    def service(self, code="12260", offset=30):
        scheduled = self.departure["scheduled"] + offset * 60
        return {
            **self.departure,
            "train": code,
            "scheduled": scheduled,
            "expected": scheduled,
            "destination": "CDG",
        }

    def test_live_backup_baseline_and_reordering(self):
        candidate = self.service()
        other = self.service("12560", 50)
        rows = self.later(other, candidate, candidate)
        self.assertEqual([r["train"] for r in rows], ["12260", "12560"])
        self.assertEqual(rows[0]["usableMin"], 65)
        self.assertEqual(rows[0]["probability"], 0.140685)
        candidate["expected"] += 30 * 60
        changed = self.later(other, candidate)
        self.assertEqual(changed[1]["train"], "12260")
        self.assertEqual(changed[1]["probability"], rows[0]["probability"])
        self.assertEqual(changed[1]["usableMin"], 95)

    def test_backup_window_and_route(self):
        row = self.service()
        self.assertEqual(
            self.later(
                row | {"cancelled": True},
                row | {"destination": "UMB"},
                self.service("12045"),
                self.service("11842"),
                self.service(offset=0),
                self.service(offset=1441),
            ),
            [],
        )
        self.assertIsNone(self.later(self.service(offset=1440))[0]["probability"])
        self.departure["expected"] += 40 * 60
        self.assertEqual(self.later(row), [])

    def test_backup_freshness(self):
        row = self.service()
        self.assertTrue(self.later(row, elapsed=3)[0]["provisional"])
        self.assertIsNone(self.later(row, elapsed=18)[0]["usableMin"])
        self.assertFalse(self.later(row, elapsed=29)[0]["live"])
        self.assertIsNone(
            self.later(row | {"expected": None, "observed": None})[0]["usableMin"]
        )

    def test_backup_cutoff(self):
        row = self.service()
        self.arrival["expected"] = row["expected"] - 30 * 60
        self.assertEqual(self.later(row), [])
        self.arrival["expected"] -= 60
        self.assertEqual(self.later(row)[0]["usableMin"], 15)

    def test_overnight_other_station_and_allowances(self):
        self.arrival["station"] = self.departure["station"] = "PUNE"
        self.departure["scheduled"] += 6 * 3600
        self.departure["expected"] += 6 * 3600
        self.payload["allowances"] = [12, 7, 4]
        result = assess(self.payload, self.now)
        self.assertEqual(result["usableMin"], 388)
        self.assertIsNone(result["historical"]["shortfallProbability"])
        self.payload["allowances"] = [True, 7, 4]
        with self.assertRaises(ValueError):
            assess(self.payload, self.now)

    def test_custom_transfer_probability(self):
        result = assess(self.payload | {"allowances": [12, 8, 4]}, self.now)
        self.assertEqual(result["usableMin"], 27)
        self.assertEqual(result["historical"]["shortfallProbability"], 0.363041)
