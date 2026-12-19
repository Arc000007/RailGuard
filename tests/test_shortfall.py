import hashlib
import json
from pathlib import Path
from unittest import TestCase

from analysis.train import calibrate, fit, pairs
from backend.inference import handler
from backend.shortfall import MODEL, metadata, predict, schedules, shortfall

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
        event = {
            "routeKey": "POST /v1/historical-shortfall",
            "body": json.dumps(SAMPLE),
        }
        reply = handler(event, None)
        self.assertEqual(reply["statusCode"], 200)
        self.assertEqual(handler(event | {"body": "[]"}, None)["statusCode"], 422)
        result = json.loads(reply["body"])
        self.assertEqual(result["shortfallProbability"], 0.118093)
        self.assertEqual(result["model"], MODEL)
        self.assertNotIn("missProbability", result)

    def test_abstain(self):
        for change in [
            {"station": "BCT"},
            {"incoming": "99999"},
            {"requiredMin": 91},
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

    def test_exactly_enough_time(self):
        self.assertEqual(shortfall([14, 15, 15, 16], 15), metadata()["mapping"][12])

    def test_personalized(self):
        sample = {
            "station": "PUNE",
            "incoming": "11009",
            "outgoing": "99834",
            "arrivalIST": "21:50",
            "departureIST": "22:10",
            "requiredMin": 24,
        }
        score = predict(sample)
        self.assertEqual(score["pairedObservations"], 25)
        self.assertEqual(score["shortfallProbability"], 0.506233)
        curve = [
            predict(sample | {"requiredMin": m})["shortfallProbability"]
            for m in range(5, 91)
        ]
        self.assertEqual(curve, sorted(curve))
        self.assertEqual(curve, [r["probability"] for r in score["sensitivity"]])
        self.assertIsNone(predict(sample | {"requiredMin": 4})["shortfallProbability"])
        self.assertIn("11009|1310|99834|1330", schedules("PUNE"))

    def test_release_consistency(self):
        root = Path(__file__).resolve().parents[1]
        report = json.loads((root / "analysis/national-validation.json").read_text())
        self.assertEqual(report["model"], MODEL)
        self.assertEqual(
            hashlib.sha256((root / "backend/india.zip").read_bytes()).hexdigest(),
            report["sha256"],
        )
        for row in report["minutes"].values():
            self.assertEqual(
                sum(b["n"] for b in row["reliability"]), report["testPairs"]
            )
            self.assertLess(row["brier"]["calibrated"], row["brier"]["gapOnly"])
