from unittest import TestCase

from backend.dashboard import preview

SETTINGS = {"walkMin": 8, "personalMin": 5, "boardingMin": 3, "custom": None}


class Dashboard(TestCase):
    def test_replay(self):
        frames = preview(SETTINGS)
        self.assertEqual([f["decision"]["usableMin"] for f in frames], [29, 14, -6, 19])
        self.assertEqual(frames[0]["alerts"], [])
        self.assertEqual(frames[2]["decision"]["ages"], (0, 2))
        self.assertEqual(frames[2]["alternatives"][0]["usableMin"], 39)
        self.assertFalse(frames[2]["alternatives"][0]["verified"])
        self.assertEqual(frames[3]["alerts"], ["TIGHT", "LIKELY_TO_MISS", "RECOVERED"])

    def test_custom(self):
        (frame,) = preview(SETTINGS | {"custom": [675, 670]})
        self.assertEqual(frame["decision"]["usableMin"], -21)
        self.assertEqual(frame["alternatives"][0]["id"], "DEMO-404")
        self.assertEqual(preview(SETTINGS | {"walkMin": 1440})[0]["alternatives"], [])

    def test_reject_invalid(self):
        for patch in [
            {"custom": [0, 1440]},
            {"custom": [True, 2]},
            {"custom": []},
            {"walkMin": -1},
            {"boardingMin": 1.5},
            {"token": "unexpected"},
        ]:
            with self.assertRaises(ValueError):
                preview(SETTINGS | patch)
