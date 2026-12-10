import unittest

from src.intelligence.jane_street import binary_scenario, committee_assessment
from src.intelligence.phase3_committee import evaluate


class JaneStreetTests(unittest.TestCase):
    def test_positive_ev_with_minority_wins(self):
        r = binary_scenario(.42, 20, 10, .8, .30, .55)
        self.assertAlmostEqual(r["expected_value"], 1.8)
        self.assertAlmostEqual(r["break_even_probability"], .36)
        self.assertAlmostEqual(r["ev_low"], -1.8)
        self.assertAlmostEqual(r["ev_high"], 5.7)
        self.assertEqual(r["state"], "HYPOTHETICAL")

    def test_high_win_rate_can_have_negative_ev(self):
        self.assertLess(binary_scenario(.8, .2, 1, 0, .8, .8)["expected_value"], 0)

    def test_invalid_inputs(self):
        for args in [(1.1, 2, 1, 0, 0, 1), (.4, 0, 1, 0, 0, 1),
                     (.4, 2, 1, -1, 0, 1), (.4, 2, 1, 0, .5, 1),
                     (.4, float("nan"), 1, 0, 0, 1)]:
            with self.assertRaises(ValueError):
                binary_scenario(*args)

    def test_committee_abstains_even_on_high_rank(self):
        r = committee_assessment({"opportunity_score": 100, "price_status": "VALID"})
        self.assertEqual(r["state"], "ABSTAIN")
        self.assertEqual(r["confidence"], "UNAVAILABLE")

    def test_integrated_no_data_fail_closed(self):
        r = evaluate({})
        self.assertEqual(r["engines"]["Jane Street"]["state"], "ABSTAIN")
        self.assertEqual(r["action"], "NO TRADE")


if __name__ == "__main__":
    unittest.main()
