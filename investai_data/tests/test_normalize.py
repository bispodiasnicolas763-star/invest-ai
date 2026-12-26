"""Testes de normalizacao (canonicos -> Bar)."""

import sys
import unittest
from datetime import timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.errors import ContractError
from investai_data.normalize import (
    bar_to_canonical,
    canonical_to_bar,
    epoch_ms_to_datetime,
)

VALID_ROW = {
    "open_time_ms": 1_700_000_000_000,
    "open": 100.0,
    "high": 110.0,
    "low": 95.0,
    "close": 105.0,
    "volume": 1000.0,
}


class TestEpochConversion(unittest.TestCase):
    def test_epoch_ms_to_utc(self):
        moment = epoch_ms_to_datetime(0)
        self.assertEqual(moment.tzinfo, timezone.utc)
        self.assertEqual(moment.year, 1970)


    def test_epoch_rejects_boolean_fractional_and_huge_values(self):
        for value in (True, 1.5, 10 ** 10_000, float("inf")):
            with self.subTest(value_type=type(value).__name__), self.assertRaises(ContractError):
                epoch_ms_to_datetime(value)

    def test_epoch_ms_invalid(self):
        with self.assertRaises(ContractError):
            epoch_ms_to_datetime("ontem")
        with self.assertRaises(ContractError):
            epoch_ms_to_datetime(None)


class TestCanonicalToBar(unittest.TestCase):
    def test_valid_row(self):
        bar = canonical_to_bar(VALID_ROW, "BTCUSDT", "1h")
        self.assertEqual(bar.symbol, "BTCUSDT")
        self.assertEqual(bar.timeframe, "1h")
        self.assertEqual(bar.open, 100.0)
        self.assertEqual(bar.volume, 1000.0)
        self.assertEqual(bar.open_time.tzinfo, timezone.utc)

    def test_missing_field(self):
        row = dict(VALID_ROW)
        del row["close"]
        with self.assertRaises(ContractError):
            canonical_to_bar(row, "BTCUSDT", "1h")

    def test_not_a_dict(self):
        with self.assertRaises(ContractError):
            canonical_to_bar([1, 2, 3], "BTCUSDT", "1h")

    def test_roundtrip(self):
        bar = canonical_to_bar(VALID_ROW, "BTCUSDT", "1h")
        again = bar_to_canonical(bar)
        self.assertEqual(again["open_time_ms"], VALID_ROW["open_time_ms"])
        self.assertEqual(again["close"], VALID_ROW["close"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
