from datetime import datetime, timezone, timedelta
import unittest

from src.intelligence.decision_journal import pretrade_record, posttrade_record


class DecisionJournalTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 2, tzinfo=timezone.utc)
        self.pre = pretrade_record("SPX500", "DEM_REJECTION", "intraday", "LONG",
                                   6000, 5990, 6020, 1, .42, .30, .55,
                                   "Hypothesis", "Assumed, not calibrated",
                                   "Stop or time limit", self.now)

    def test_loss_does_not_imply_bad_process(self):
        post = posttrade_record(self.pre, 6000, 5990, 1, "FOLLOWED_PLAN",
                                "Stopped per plan", self.now + timedelta(hours=1))
        self.assertAlmostEqual(post["net_r"], -1.1)
        self.assertEqual(post["realized_outcome"], "LOSS")
        self.assertEqual(post["process_adherence"], "FOLLOWED_PLAN")
        self.assertEqual(post["decision_quality"], "UNVALIDATED")

    def test_tampering_and_time(self):
        changed = dict(self.pre, probability=.90)
        with self.assertRaises(ValueError):
            posttrade_record(changed, 6000, 6020, 1, "UNKNOWN", "Review", self.now + timedelta(hours=1))
        with self.assertRaises(ValueError):
            posttrade_record(self.pre, 6000, 6020, 1, "UNKNOWN", "Review", self.now)

    def test_positive_outcome_may_be_off_plan(self):
        post = posttrade_record(self.pre, 6000, 6030, 1, "DEVIATED",
                                "Changed exit", self.now + timedelta(hours=1))
        self.assertEqual(post["realized_outcome"], "WIN")
        self.assertEqual(post["process_adherence"], "DEVIATED")


if __name__ == "__main__":
    unittest.main()
