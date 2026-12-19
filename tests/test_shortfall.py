import json
from pathlib import Path
from unittest import TestCase

from analysis.train import calibrate, fit, pairs
from backend.api import dispatch
from backend.shortfall import MODEL, predict, schedules

SAMPLE = {
    "station": "NDLS",
    "incoming": "12138",
    "outgoing": "12015",
    "arrivalIST": "04:55",
    "departureIST": "06:10",
    "requiredMin": 16,
}


class Shortfall(TestCase):
    def test_api(self):
        code, result = dispatch(
            None, {"routeKey": "POST /v1/historical-shortfall", "body": json.dumps(SAMPLE)}, None
        )
        self.assertEqual(code, 200)
        self.assertEqual(result["shortfallProbability"], 0.138857)
        self.assertEqual(result["model"], MODEL)
        self.assertNotIn("missProbability", result)

    def test_abstain(self):
        for change in [
            {"station": "BCT"},
            {"incoming": "99999"},
            {"requiredMin": 17},
            {"arrivalIST": "04:56"},
            {"departureIST": "00:10"},
        ]:
            self.assertIsNone(predict(SAMPLE | change)["shortfallProbability"])

    def test_invalid(self):
        for change in [
            {"station": "ndls"},
            {"requiredMin": True},
            {"arrivalIST": "24:01"},
            {"incoming": "1213"},
            {"outgoing": "12138"},
            {"delay": 10},
        ]:
            with self.assertRaises(ValueError):
                predict(SAMPLE | change)

    def test_labels(self):
        arrivals = {(1, "12345"): (60, 5)}
        departures = {
            (1, "23456"): (81, 0),
            (1, "34567"): (80, 0),
            (1, "12345"): (75, 0),
            (2, "45678"): (80, 0),
            (1, "56789"): (80, 1),
        }
        self.assertEqual([y for _, _, y in pairs((arrivals, departures))], [0, 1, 0])

    def test_support_and_delay_distribution(self):
        arrivals = {(d, "12345"): (60, d) for d in range(15)}
        departures = {(d, "23456"): (81, 0) for d in range(15)}
        self.assertEqual(list(fit((arrivals, departures)).values()), [(9 / 15, 15, 15)])
        arrivals.pop((1, "12345"))
        self.assertFalse(fit((arrivals, departures)))

    def test_monotonic_pooling(self):
        result = calibrate([(0, 0), (0.2, 1), (0.3, 0), (0.3, 0), (1, 1)])
        self.assertEqual(result, sorted(result))
        self.assertEqual(result[2:4], [1 / 3, 1 / 3])
        with self.assertRaises(ValueError):
            calibrate([])

    def test_release_consistency(self):
        report = json.loads(
            (Path(__file__).resolve().parents[1] / "analysis/validation.json").read_text()
        )
        self.assertEqual(report["model"], MODEL)
        self.assertEqual(len(schedules()), report["supportedSchedules"])
        self.assertEqual(sum(b["n"] for b in report["reliability"]), report["n"])
        for key, (probability, na, nb) in schedules().items():
            incoming, a, outgoing, b = key.split("|")
            self.assertNotEqual(incoming, outgoing)
            self.assertTrue(10 <= int(b) - int(a) <= 120)
            self.assertTrue(0 <= probability <= 1)
            self.assertIn(probability, report["mapping"])
            self.assertGreaterEqual(min(na, nb), 15)
