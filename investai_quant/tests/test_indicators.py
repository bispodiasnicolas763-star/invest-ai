"""Testes do investai_quant — indicadores tecnicos."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_quant.indicators import (
    atr,
    bollinger,
    ema,
    rolling_mean,
    rolling_std,
    rsi,
)


class TestRollingMean(unittest.TestCase):
    def test_known_values(self):
        values = [1, 2, 3, 4, 5]
        result = rolling_mean(values, 3)
        self.assertEqual(result[:2], [None, None])
        self.assertAlmostEqual(result[2], 2.0)
        self.assertAlmostEqual(result[3], 3.0)
        self.assertAlmostEqual(result[4], 4.0)

    def test_invalid_period(self):
        with self.assertRaises(ValueError):
            rolling_mean([1, 2], 0)


class TestRollingStd(unittest.TestCase):
    def test_constant_series_is_zero(self):
        result = rolling_std([5.0] * 10, 5)
        self.assertAlmostEqual(result[-1], 0.0)

    def test_known_values(self):
        # janela [2,4,4,4,5,5,7,9] -> desvio pop. de 2.0 (exemplo classico)
        values = [2, 4, 4, 4, 5, 5, 7, 9]
        result = rolling_std(values, 8)
        self.assertAlmostEqual(result[-1], 2.0)

    def test_warmup_none(self):
        result = rolling_std([1.0, 2.0], 3)
        self.assertEqual(result, [None, None])


class TestEma(unittest.TestCase):
    def test_seed_is_sma(self):
        values = [1, 2, 3, 4, 5]
        result = ema(values, 3)
        self.assertIsNone(result[1])
        self.assertAlmostEqual(result[2], 2.0)  # media dos 3 primeiros

    def test_recursion(self):
        values = [1, 2, 3, 4, 5]
        result = ema(values, 3)
        alpha = 2 / 4
        expected = alpha * 4 + (1 - alpha) * 2.0
        self.assertAlmostEqual(result[3], expected)


class TestRsi(unittest.TestCase):
    def test_all_gains_is_100(self):
        closes = [float(i) for i in range(1, 32)]
        result = rsi(closes, 14)
        self.assertIsNone(result[13])
        self.assertAlmostEqual(result[-1], 100.0)

    def test_all_losses_is_zero(self):
        closes = [float(100 - i) for i in range(0, 31)]
        result = rsi(closes, 14)
        self.assertAlmostEqual(result[-1], 0.0)

    def test_bounds(self):
        import random

        rng = random.Random(123)
        closes = [100.0]
        for _ in range(100):
            closes.append(closes[-1] * (1 + rng.uniform(-0.02, 0.02)))
        for value in rsi(closes, 14):
            if value is not None:
                self.assertGreaterEqual(value, 0.0)
                self.assertLessEqual(value, 100.0)

    def test_too_short(self):
        self.assertEqual(rsi([1.0, 2.0], 14), [None, None])

    def test_invalid_period(self):
        with self.assertRaises(ValueError):
            rsi([1.0] * 20, 1)


class TestAtr(unittest.TestCase):
    def test_constant_range(self):
        n = 30
        highs = [110.0] * n
        lows = [95.0] * n
        closes = [100.0] * n
        result = atr(highs, lows, closes, 14)
        self.assertIsNone(result[12])
        # TR constante = 15 => ATR converge para 15
        self.assertAlmostEqual(result[-1], 15.0)

    def test_matches_manual_tr(self):
        highs = [10, 12, 11, 13, 14, 13, 15, 16]
        lows = [9, 10, 9.5, 11, 12, 11.5, 13, 14]
        closes = [9.5, 11, 10.5, 12.5, 13, 12.5, 14.5, 15]
        period = 3
        result = atr(highs, lows, closes, period)
        # TR[1] = max(2, |12-9.5|, |10-9.5|) = 2.5
        # semente = media de [TR proprio barra0 (=1), TR1, TR2]
        tr0 = highs[0] - lows[0]
        tr1 = max(12 - 10, abs(12 - 9.5), abs(10 - 9.5))
        tr2 = max(11 - 9.5, abs(11 - 11), abs(9.5 - 11))
        seed = (tr0 + tr1 + tr2) / 3
        self.assertAlmostEqual(result[3], seed)

    def test_size_mismatch(self):
        with self.assertRaises(ValueError):
            atr([1, 2], [1], [1, 2], 1)


class TestBollinger(unittest.TestCase):
    def test_band_structure(self):
        closes = [float(100 + i % 5) for i in range(30)]
        result = bollinger(closes, 20, 2.0)
        self.assertIsNone(result[18])
        upper, middle, lower = result[-1]
        self.assertGreater(upper, middle)
        self.assertGreater(middle, lower)

    def test_constant_series_bands_collapse(self):
        closes = [50.0] * 25
        upper, middle, lower = bollinger(closes, 20)[-1]
        self.assertAlmostEqual(upper, middle)
        self.assertAlmostEqual(middle, lower)


class TestIndicatorInputHardening(unittest.TestCase):
    def test_series_rejects_non_finite_bool_and_huge_values(self):
        for values in (
            [1.0, float("nan")],
            [1.0, float("inf")],
            [1.0, True],
            [1.0, 10 ** 10_000],
        ):
            with self.subTest(values_type=type(values[-1]).__name__):
                with self.assertRaises(ValueError):
                    rolling_mean(values, 1)

    def test_period_requires_integer_not_bool_or_float(self):
        for period in (True, 2.0, "2"):
            with self.subTest(period=period):
                with self.assertRaises(ValueError):
                    ema([1.0, 2.0, 3.0], period)

    def test_rsi_rejects_invalid_sequence_type_cleanly(self):
        for values in (None, "123", [1.0, object()]):
            with self.subTest(value_type=type(values).__name__):
                with self.assertRaises(ValueError):
                    rsi(values, 2)

    def test_atr_rejects_invalid_ohlc_and_overflowing_ranges(self):
        with self.assertRaises(ValueError):
            atr([10, 9], [9, 10], [9.5, 9.5], 1)
        with self.assertRaises(ValueError):
            atr([1e308, 1e308, 1e308], [1.0, 1.0, 1.0], [1.0, 1.0, 1.0], 2)

    def test_bollinger_rejects_non_finite_multiplier(self):
        for multiplier in (float("nan"), float("inf"), True, 10 ** 10_000):
            with self.subTest(multiplier_type=type(multiplier).__name__):
                with self.assertRaises(ValueError):
                    bollinger([1.0, 2.0, 3.0], 2, multiplier)


if __name__ == "__main__":
    unittest.main(verbosity=2)
