from unittest import TestCase
from unittest.mock import patch

from backend.winter import simulate, visibility_band, weather


class Winter(TestCase):
    def test_visibility_boundaries(self):
        for value, band in [
            (None, "Unknown"),
            (199, "Very low visibility"),
            (200, "Low visibility"),
            (999, "Low visibility"),
            (1000, "No visibility flag"),
        ]:
            self.assertEqual(visibility_band(value, 0), band)
        self.assertEqual(visibility_band(5000, 45), "Fog forecast")

    def test_separate_signals(self):
        case = {"incoming": 60, "outgoing": 0, "minutes": 16, "visibility": 150}
        first = simulate(case)
        self.assertEqual(first["current"]["margin"], -6)
        self.assertEqual(
            first["current"], simulate(case | {"visibility": 5000})["current"]
        )
        self.assertEqual([r["margin"] for r in first["options"]], [24, 44])
        later = simulate(case | {"outgoing": 25})
        self.assertEqual(later["current"]["margin"], 19)
        self.assertEqual(
            first["current"]["probability"], later["current"]["probability"]
        )
        self.assertFalse(simulate(case | {"incoming": 120})["options"])
        with self.assertRaises(ValueError):
            simulate(case | {"incoming": True})

    @patch("backend.winter.forecast")
    def test_missing_points_and_provider_outage(self, fetch):
        t = 1797687900
        payload = {
            "route": [{"station": code, "at": t} for code in ["NDLS", "ZZZZZ", "PUNE"]]
        }

        def sample(at):
            return {
                "hourly_units": {"visibility": "m"},
                "hourly": {"time": [at], "visibility": [110]},
            }

        fetch.return_value = (t, [sample(t - 1800), sample(t + 1801)])
        a, b, c = weather(payload)["stops"]
        self.assertEqual(a["forecast"]["visibility"], 110)
        self.assertIsNone(b["forecast"])
        self.assertIsNone(c["forecast"])
        self.assertEqual(len(fetch.call_args.args[0]), 2)
        fetch.side_effect = TimeoutError
        self.assertTrue(all(not r["forecast"] for r in weather(payload)["stops"]))
        with self.assertRaises(ValueError):
            weather({"route": payload["route"] * 3})
