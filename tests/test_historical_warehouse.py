import sqlite3
import unittest

from src.intelligence.historical_warehouse import store


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.record = {
            "source": "test fixture", "instrument": "SPX", "series": "PREMARKET_MAP",
            "observed_at": "2026-01-02T09:00:00-05:00",
            "available_at": None, "acquired_at": "2026-01-02T15:00:00Z",
            "quality": "UNVERIFIED", "payload": {"level": 6000},
        }

    def tearDown(self):
        self.db.close()

    def test_append_and_revision(self):
        self.assertEqual(store(self.db, [self.record]), 1)
        self.assertEqual(store(self.db, [self.record]), 0)
        revised = dict(self.record, payload={"level": 6001})
        self.assertEqual(store(self.db, [revised]), 1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM observations").fetchone()[0], 2)

    def test_availability_gate(self):
        with self.assertRaises(ValueError):
            store(self.db, [dict(self.record, quality="VALID")])
        valid = dict(self.record, quality="VALID", available_at="2026-01-02T14:15:00Z")
        self.assertEqual(store(self.db, [valid]), 1)
        with self.assertRaises(ValueError):
            store(self.db, [dict(valid, available_at="2026-01-02T16:00:00Z")])

    def test_atomic_batch(self):
        with self.assertRaises(ValueError):
            store(self.db, [self.record, dict(self.record, quality="INVALID")])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM observations").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
