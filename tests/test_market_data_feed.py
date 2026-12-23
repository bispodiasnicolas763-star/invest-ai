import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from markets import data_feed


class TestMarketDataFeed(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "market.db"
        self.patch = patch.object(data_feed, "DB_PATH", self.db_path)
        self.patch.start()
        data_feed.initialize_table()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def candle(self, close, high=None, low=None, volume=10):
        return [1000, 100.0, high or max(100.0, close),
                low or min(100.0, close), close, volume]

    def test_in_progress_candle_is_updated(self):
        self.assertEqual(
            data_feed.save_candles("BTCUSDT", [self.candle(101.0)]), 1
        )
        self.assertEqual(
            data_feed.save_candles("BTCUSDT", [self.candle(103.0)]), 1
        )
        with sqlite3.connect(self.db_path) as db:
            row = db.execute(
                "SELECT close FROM market_candles WHERE asset='BTCUSDT'"
            ).fetchone()
        self.assertEqual(row[0], 103.0)

    def test_invalid_ohlcv_is_rejected(self):
        with self.assertRaises(ValueError):
            data_feed.save_candles(
                "BTCUSDT", [[1000, 100, 99, 101, 100, 10]]
            )

    def test_non_finite_ohlcv_is_rejected(self):
        with self.assertRaises(ValueError):
            data_feed.save_candles(
                "BTCUSDT", [[1000, 100, float("inf"), 99, 100, 10]]
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
