"""Testes de validacao de qualidade (rejeicao com motivo)."""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.contracts import Bar
from investai_data.validators import (
    check_canonical,
    detect_gaps,
    sort_and_dedupe,
    summarize,
)

BASE = {
    "open_time_ms": 1_700_000_000_000,
    "open": 100.0,
    "high": 110.0,
    "low": 95.0,
    "close": 105.0,
    "volume": 1000.0,
}

UTC = timezone.utc
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


def make_bar(dt, close=100.0, volume=10.0):
    return Bar(
        symbol="BTCUSDT",
        timeframe="1h",
        open_time=dt,
        open=close,
        high=close + 1,
        low=close - 1,
        close=close,
        volume=volume,
    )


class TestCheckCanonical(unittest.TestCase):
    def test_valid_row(self):
        self.assertIsNone(check_canonical(dict(BASE)))

    def test_not_a_dict(self):
        self.assertEqual(check_canonical("x"), "NOT_A_DICT")

    def test_missing_field(self):
        row = dict(BASE)
        del row["volume"]
        self.assertEqual(check_canonical(row), "MISSING_FIELD")

    def test_non_numeric(self):
        row = dict(BASE, close="muito caro")
        self.assertEqual(check_canonical(row), "NON_NUMERIC")

    def test_non_finite(self):
        row = dict(BASE, high=float("nan"))
        self.assertEqual(check_canonical(row), "NON_FINITE")
        row = dict(BASE, volume=float("inf"))
        self.assertEqual(check_canonical(row), "NON_FINITE")

    def test_non_positive_price(self):
        row = dict(BASE, low=0.0)
        self.assertEqual(check_canonical(row), "NON_POSITIVE_PRICE")

    def test_negative_volume(self):
        row = dict(BASE, volume=-1.0)
        self.assertEqual(check_canonical(row), "NEGATIVE_VOLUME")

    def test_high_lt_low(self):
        row = dict(BASE, high=90.0, low=95.0)
        self.assertEqual(check_canonical(row), "HIGH_LT_LOW")

    def test_close_out_of_range(self):
        row = dict(BASE, close=120.0)
        self.assertEqual(check_canonical(row), "CLOSE_OUT_OF_RANGE")
        row = dict(BASE, close=90.0)
        self.assertEqual(check_canonical(row), "CLOSE_OUT_OF_RANGE")

    def test_open_out_of_range(self):
        row = dict(BASE, open=120.0)
        self.assertEqual(check_canonical(row), "OPEN_OUT_OF_RANGE")

    def test_bad_timestamp(self):
        row = dict(BASE, open_time_ms=-5)
        self.assertEqual(check_canonical(row), "INVALID_TIMESTAMP")
        row = dict(BASE, open_time_ms="amanha")
        self.assertEqual(check_canonical(row), "INVALID_TIMESTAMP")

    def test_extremely_large_numeric_values_are_rejected_cleanly(self):
        huge = 10 ** 10_000
        self.assertEqual(
            check_canonical(dict(BASE, open_time_ms=huge)),
            "INVALID_TIMESTAMP",
        )
        self.assertEqual(
            check_canonical(dict(BASE, close=huge)), "NON_FINITE"
        )

    def test_fractional_timestamp_is_rejected(self):
        self.assertEqual(
            check_canonical(dict(BASE, open_time_ms=1_700_000_000_000.5)),
            "INVALID_TIMESTAMP",
        )


class TestSortAndDedupe(unittest.TestCase):
    def test_sorts_ascending(self):
        bars = [
            make_bar(NOW),
            make_bar(NOW - timedelta(hours=1)),
            make_bar(NOW - timedelta(hours=2)),
        ]
        result = sort_and_dedupe(bars)
        times = [b.open_time for b in result]
        self.assertEqual(times, sorted(times))

    def test_drops_exact_duplicates_keeping_last(self):
        a = make_bar(NOW, close=100.0)
        b = make_bar(NOW, close=101.0)  # mesmo instante, valor novo
        result = sort_and_dedupe([a, b])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].close, 101.0)


class TestGapsAndSummary(unittest.TestCase):
    def _series(self, n, step_hours=1):
        start = NOW - timedelta(hours=n - 1)
        return [
            make_bar(start + timedelta(hours=i * step_hours))
            for i in range(n)
        ]

    def test_no_gaps(self):
        bars = self._series(5)
        report = detect_gaps(bars, "1h")
        self.assertEqual(report["missing"], 0)
        self.assertEqual(report["expected"], 5)

    def test_detects_gap(self):
        bars = self._series(3)
        # remove o do meio => buraco de 1 candle
        del bars[1]
        report = detect_gaps(bars, "1h")
        self.assertEqual(report["missing"], 1)
        self.assertEqual(len(report["gaps"]), 1)

    def test_summarize_empty(self):
        summary = summarize([], "1h", now=NOW)
        self.assertEqual(summary["count"], 0)
        self.assertTrue(summary["stale"])

    def test_summarize_fresh_series(self):
        bars = self._series(10)
        summary = summarize(bars, "1h", now=bars[-1].open_time)
        self.assertEqual(summary["count"], 10)
        self.assertFalse(summary["stale"])
        self.assertEqual(summary["missing"], 0)

    def test_summarize_stale_series(self):
        bars = self._series(5)
        # serie termina 5 horas atras => desatualizada
        summary = summarize(
            bars, "1h", now=bars[-1].open_time + timedelta(hours=5)
        )
        self.assertTrue(summary["stale"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
