from unittest import TestCase

from analysis.calibrate import evaluate


def sample(jid, day, margin, missed):
    return {
        "journeyId": jid,
        "predictedAt": f"2026-12-{day}T10:00:00Z",
        "resolvedAt": f"2026-12-{day}T12:00:00Z",
        "usableMin": str(margin),
        "missed": str(missed),
    }


class Calibration(TestCase):
    def test_temporal_holdout(self):
        rows = [
            sample("a", 10, -1, 1),
            sample("b", 11, 30, 0),
            sample("c", 12, -1, 0),
            sample("d", 13, -1, 1),
        ]
        result = evaluate(rows, "2026-12-12T11:00:00Z")
        self.assertEqual(result["bins"][0]["training"], 1)
        self.assertAlmostEqual(result["brier"], 1 / 9)
        self.assertEqual(result["baselineBrier"], 0.25)

    def test_repeated_journey(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            evaluate([sample("a", 10, 0, 0), sample("a", 13, 1, 1)], "2026-12-12T11:00:00Z")
