import unittest

from core.intelligence.atr import AverageTrueRange


class TestAverageTrueRange(unittest.TestCase):

    def make_candles(self, count):
        return [
            {"high": 11, "low": 9, "close": 10}
            for _ in range(count)
        ]

    def test_atr_constant_ranges(self):
        candles = self.make_candles(15)

        result = AverageTrueRange.calculate(candles)

        self.assertAlmostEqual(result, 2.0)

    def test_atr_uses_previous_close_for_gaps(self):
        candles = self.make_candles(15)
        candles[-1] = {
            "high": 13,
            "low": 9,
            "close": 12,
        }

        result = AverageTrueRange.calculate(candles)

        self.assertAlmostEqual(result, 2 + (2 / 14))

    def test_wilder_smoothing(self):
        candles = self.make_candles(16)
        candles[-1] = {
            "high": 13,
            "low": 9,
            "close": 12,
        }

        result = AverageTrueRange.calculate(candles)

        self.assertAlmostEqual(result, 2 + (2 / 14))

    def test_insufficient_candles(self):
        with self.assertRaises(ValueError):
            AverageTrueRange.calculate(self.make_candles(14))

    def test_invalid_period(self):
        candles = self.make_candles(15)

        for period in [0, -1, True, 1.5]:
            with self.subTest(period=period):
                with self.assertRaises(ValueError):
                    AverageTrueRange.calculate(candles, period)

    def test_invalid_ohlc(self):
        candles = self.make_candles(15)
        candles[-1] = {
            "high": 8,
            "low": 9,
            "close": 9,
        }

        with self.assertRaises(ValueError):
            AverageTrueRange.calculate(candles)

    def test_non_finite_ohlc(self):
        candles = self.make_candles(15)
        candles[-1]["high"] = float("nan")

        with self.assertRaises(ValueError):
            AverageTrueRange.calculate(candles)

    def test_long_stop(self):
        stop = AverageTrueRange.stop_price(
            entry=100,
            side="LONG",
            atr=5,
            multiplier=2,
        )

        self.assertAlmostEqual(stop, 90)

    def test_short_stop(self):
        stop = AverageTrueRange.stop_price(
            entry=100,
            side="SHORT",
            atr=5,
            multiplier=2,
        )

        self.assertAlmostEqual(stop, 110)

    def test_invalid_stop_side(self):
        with self.assertRaises(ValueError):
            AverageTrueRange.stop_price(100, "BUY", 5)

    def test_stop_must_remain_positive(self):
        with self.assertRaises(ValueError):
            AverageTrueRange.stop_price(5, "LONG", 3, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
