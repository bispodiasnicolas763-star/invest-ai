"""Testes offline da importacao CSV multi-mercado."""

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.errors import ProviderError
from investai_core.storage import Database
from investai_data import CandleStore, DataService, ProviderRegistry
from investai_data.sources.csv_history import CsvHistorySource


class TestCsvHistorySource(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, content):
        path = self.root / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_imports_equity_and_preserves_adjusted_flag(self):
        path = self.write(
            "history.csv",
            "symbol,timeframe,timestamp,open,high,low,close,volume,adjusted\n"
            "PETR4,1d,2026-12-22T00:00:00-03:00,10,11,9,10.5,1000,true\n"
            "VALE3,1d,2026-12-22T00:00:00-03:00,20,21,19,20.5,2000,false\n",
        )
        source = CsvHistorySource(path, asset_class="EQUITY")
        rows = source.fetch_rows("PETR4", "1d", limit=10)
        self.assertEqual(len(rows), 1)
        self.assertIs(rows[0]["adjusted"], True)
        self.assertEqual(rows[0]["open_time_ms"], 1_797_908_400_000)

    def test_imports_epoch_ms_and_filters_symbol_timeframe(self):
        path = self.write(
            "history.csv",
            "open_time_ms,symbol,timeframe,open,high,low,close,volume\n"
            "1797897600000,BTCUSDT,1h,100,102,99,101,5\n"
            "1797897600000,ETHUSDT,1h,10,12,9,11,8\n"
            "1797897600000,BTCUSDT,4h,100,102,99,101,5\n",
        )
        source = CsvHistorySource(path, asset_class="CRYPTO")
        rows = source.fetch_rows("BTCUSDT", "1h", limit=5)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["open"], 100.0)

    def test_invalid_numeric_is_left_for_canonical_pipeline(self):
        path = self.write(
            "bad.csv",
            "open_time_ms,open,high,low,close,volume\n"
            "1797897600000,NaN,102,99,101,5\n",
        )
        registry = ProviderRegistry()
        registry.register(CsvHistorySource(path, asset_class="ETF"))
        result = DataService(registry).fetch(
            "csv_history", "SPY", "1d", persist=False
        )
        self.assertEqual(result.accepted, 0)
        self.assertEqual(result.rejected, 1)
        self.assertIn("NON_FINITE", result.stats["reasons"])

    def test_service_persists_non_crypto_asset_class_and_adjusted(self):
        path = self.write(
            "history.csv",
            "open_time_ms,open,high,low,close,volume,adjusted\n"
            "1797897600000,50,52,49,51,100,true\n",
        )
        registry = ProviderRegistry()
        registry.register(CsvHistorySource(path, asset_class="ETF"))
        store = CandleStore(Database(self.root / "candles.db"))
        result = DataService(registry, store).fetch(
            "csv_history", "IVVB11", "1d", persist=True
        )
        self.assertEqual(result.stats["asset_class"], "ETF")
        self.assertEqual(result.stats["persisted"], 1)
        loaded = store.load("IVVB11", "1d")
        self.assertEqual(loaded[0].asset_class, "ETF")
        self.assertTrue(loaded[0].adjusted)

    def test_naive_iso_timestamp_is_rejected(self):
        path = self.write(
            "naive.csv",
            "timestamp,open,high,low,close,volume\n"
            "2026-12-22T00:00:00,10,11,9,10,1\n",
        )
        with self.assertRaises(ProviderError):
            CsvHistorySource(path).fetch_rows("X", "1d")

    def test_duplicate_normalized_headers_are_rejected(self):
        path = self.write(
            "duplicate.csv",
            "open, Open,high,low,close,volume,open_time_ms\n"
            "10,10,11,9,10,1,1797897600000\n",
        )
        with self.assertRaises(ProviderError):
            CsvHistorySource(path).fetch_rows("X", "1d")

    def test_extra_csv_values_are_rejected(self):
        path = self.write(
            "extra.csv",
            "open_time_ms,open,high,low,close,volume\n"
            "1797897600000,10,11,9,10,1,unexpected\n",
        )
        with self.assertRaises(ProviderError):
            CsvHistorySource(path).fetch_rows("X", "1d")

    def test_blank_lines_are_ignored(self):
        path = self.write(
            "blank.csv",
            "open_time_ms,open,high,low,close,volume\n\n"
            "1797897600000,10,11,9,10,1\n\n",
        )
        self.assertEqual(
            len(CsvHistorySource(path).fetch_rows("X", "1d")), 1
        )

    def test_invalid_adjusted_marker_is_rejected_by_pipeline(self):
        path = self.write(
            "adjusted.csv",
            "open_time_ms,open,high,low,close,volume,adjusted\n"
            "1797897600000,10,11,9,10,1,yes\n",
        )
        registry = ProviderRegistry()
        registry.register(CsvHistorySource(path))
        result = DataService(registry).fetch(
            "csv_history", "X", "1d", persist=False
        )
        self.assertEqual(result.accepted, 0)
        self.assertEqual(result.stats["reasons"], {"INVALID_ADJUSTED": 1})

    def test_invalid_limit_rejected(self):
        path = self.write("empty.csv", "open_time_ms,open,high,low,close,volume\n")
        for value in (True, 0, -1, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                CsvHistorySource(path).fetch_rows("X", "1d", limit=value)


if __name__ == "__main__":
    unittest.main(verbosity=2)
