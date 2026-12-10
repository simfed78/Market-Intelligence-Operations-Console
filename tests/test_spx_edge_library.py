import csv
import io
import unittest

from src.intelligence.spx_edge_library import FIELDS, parse_events, evaluate_library


def row(i=1, **overrides):
    data = dict(event_id=str(i), setup="DEM_REJECTION", instrument="SPX500",
                rules_version="dem-v1", regime="positive_gamma",
                feature_available_at="2026-01-02T09:00:00-05:00",
                signal_at="2026-01-02T10:00:00-05:00",
                entry_at="2026-01-02T10:05:00-05:00",
                exit_at="2026-01-02T10:20:00-05:00",
                direction="LONG", entry="6000", stop="5990", target="6020",
                exit_price="6020", exit_reason="TARGET", cost_points="1",
                source="synthetic test fixture", quality="VALID")
    return {**data, **overrides}


def parse(*rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)
    return parse_events(buf.getvalue())


class EdgeLibraryTests(unittest.TestCase):
    def test_net_r(self):
        self.assertAlmostEqual(parse(row())[0]["net_r"], 1.9)
        self.assertAlmostEqual(parse(row(direction="SHORT", stop="6010", target="5980", exit_price="5980"))[0]["net_r"], 1.9)
        self.assertAlmostEqual(parse(row(exit_price="5985", exit_reason="STOP"))[0]["net_r"], -1.6)

    def test_reject_bad_inputs(self):
        for bad in (row(quality="SYNTHETIC"), row(cost_points="-1"),
                    row(feature_available_at="2026-01-02T10:01:00-05:00"),
                    row(exit_price="6001"), row(stop="6001")):
            with self.assertRaises(ValueError):
                parse(bad)
        with self.assertRaises(ValueError):
            parse(row(), row())

    def test_holdout_and_purge(self):
        rows = [row(), row(2), row(3, signal_at="2026-01-02T10:30:00-05:00",
                                   entry_at="2026-01-02T10:35:00-05:00",
                                   exit_at="2026-01-02T11:10:00-05:00"),
                row(4, signal_at="2026-01-02T11:10:00-05:00",
                    entry_at="2026-01-02T11:15:00-05:00",
                    exit_at="2026-01-02T11:30:00-05:00",
                    exit_price="5990", exit_reason="STOP")]
        result = evaluate_library(parse(*rows), "2026-01-02T11:00:00-05:00")[0]
        self.assertEqual(result["overlap_excluded"], 1)
        self.assertEqual(result["boundary_purged"], 1)
        self.assertEqual(result["train"]["n"], 1)
        self.assertEqual(result["holdout"]["n"], 1)
        self.assertAlmostEqual(result["holdout"]["net_ev_r"], -1.1)
        self.assertAlmostEqual(result["holdout_stress"]["net_ev_r"], -1.2)
        self.assertEqual(result["brier_baseline"], 1.0)
        self.assertEqual(result["state"], "INSUFFICIENT_SAMPLE")

    def test_no_data(self):
        self.assertEqual(evaluate_library([], "2026-02-01T00:00:00Z"), [])


if __name__ == "__main__":
    unittest.main()
