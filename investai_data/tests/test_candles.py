"""Testes do CandleStore (cache SQLite com UPSERT)."""

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.contracts import Bar
from investai_core.errors import ContractError
from investai_core.storage import Database
from investai_data.candles import CandleStore

UTC = timezone.utc
START = datetime(2026, 12, 22, 0, 0, tzinfo=UTC)


def make_bar(offset_hours, close=100.0):
    return Bar(
        symbol="BTCUSDT",
        timeframe="1h",
        open_time=START + timedelta(hours=offset_hours),
        open=close,
        high=close + 1,
        low=close - 1,
        close=close,
        volume=42.0,
    )


class TestCandleStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CandleStore(Database(Path(self.tmp.name) / "c.db"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_and_load_roundtrip(self):
        bars = [make_bar(i) for i in range(5)]
        self.assertEqual(self.store.save(bars, source="teste"), 5)
        loaded = self.store.load("BTCUSDT", "1h")
        self.assertEqual(len(loaded), 5)
        self.assertEqual(loaded[0].open_time, bars[0].open_time)
        self.assertEqual(loaded[-1].close, bars[-1].close)

    def test_upsert_updates_existing(self):
        self.store.save([make_bar(0, close=100.0)])
        # mesma chave primaria, valor novo => atualiza
        self.store.save([make_bar(0, close=105.0)])
        loaded = self.store.load("BTCUSDT", "1h")
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].close, 105.0)

    def test_load_range_filter(self):
        bars = [make_bar(i) for i in range(10)]
        self.store.save(bars)
        mid = int((START + timedelta(hours=5)).timestamp() * 1000)
        loaded = self.store.load("BTCUSDT", "1h", start_ms=mid)
        self.assertEqual(len(loaded), 5)

    def test_load_limit(self):
        self.store.save([make_bar(i) for i in range(10)])
        loaded = self.store.load("BTCUSDT", "1h", limit=3)
        self.assertEqual(len(loaded), 3)

    def test_latest_and_last_time(self):
        self.assertIsNone(self.store.latest("BTCUSDT", "1h"))
        self.assertIsNone(self.store.last_time_ms("BTCUSDT", "1h"))
        self.store.save([make_bar(0), make_bar(1)])
        latest = self.store.latest("BTCUSDT", "1h")
        self.assertEqual(latest.open_time, START + timedelta(hours=1))
        self.assertIsNotNone(self.store.last_time_ms("BTCUSDT", "1h"))

    def test_count_by_symbol(self):
        self.store.save([make_bar(i) for i in range(3)])
        self.assertEqual(self.store.count("BTCUSDT"), 3)
        self.assertEqual(self.store.count(), 3)
        self.assertEqual(self.store.count("ETHUSDT"), 0)

    def test_empty_save(self):
        self.assertEqual(self.store.save([]), 0)

    def test_invalid_table_name_rejected(self):
        with self.assertRaises(ContractError):
            CandleStore(Database(Path(self.tmp.name) / "c.db"),
                       table="candles; DROP TABLE x--")

    def test_load_ordering_is_ascending(self):
        bars = [make_bar(2), make_bar(0), make_bar(1)]
        self.store.save(bars)
        loaded = self.store.load("BTCUSDT", "1h")
        times = [b.open_time for b in loaded]
        self.assertEqual(times, sorted(times))


if __name__ == "__main__":
    unittest.main(verbosity=2)
