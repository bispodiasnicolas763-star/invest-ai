"""Testes do investai_quant — estrategias."""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.contracts import Bar
from investai_quant.strategies import (
    MovingAverageCross,
    RsiReversion,
    VolatilityBreakout,
)

UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)


def make_bars(closes, start=START, step_hours=1):
    bars = []
    for i, close in enumerate(closes):
        bars.append(
            Bar(
                symbol="BTCUSDT",
                timeframe="1h",
                open_time=start + timedelta(hours=i * step_hours),
                open=close,
                high=close * 1.01,
                low=close * 0.99,
                close=close,
                volume=10.0,
            )
        )
    return bars


class TestMovingAverageCross(unittest.TestCase):
    def test_invalid_params(self):
        with self.assertRaises(ValueError):
            MovingAverageCross(fast=20, slow=10)

    def test_warmup(self):
        strategy = MovingAverageCross(fast=3, slow=5)
        bars = make_bars([100.0] * 4)
        signal = strategy.evaluate(bars, 3)
        self.assertEqual(signal.action, "FLAT")
        self.assertEqual(signal.reason["status"], "WARMUP")

    def test_uptrend_goes_long(self):
        strategy = MovingAverageCross(fast=3, slow=5)
        closes = [100, 101, 102, 103, 104, 105, 106, 107, 108, 110]
        signal = strategy.evaluate(make_bars([float(c) for c in closes]))
        self.assertEqual(signal.action, "LONG")
        self.assertGreater(signal.strength, 0)
        self.assertIn("fast_ema", signal.reason)

    def test_downtrend_is_flat(self):
        strategy = MovingAverageCross(fast=3, slow=5)
        closes = [110, 109, 108, 107, 106, 105, 104, 103, 102, 100]
        signal = strategy.evaluate(make_bars([float(c) for c in closes]))
        self.assertEqual(signal.action, "FLAT")

    def test_downtrend_can_emit_short_when_enabled(self):
        strategy = MovingAverageCross(fast=3, slow=5, allow_short=True)
        closes = [110, 109, 108, 107, 106, 105, 104, 103, 102, 100]
        signal = strategy.evaluate(make_bars([float(c) for c in closes]))
        self.assertEqual(signal.action, "SHORT")


class TestRsiReversion(unittest.TestCase):
    def test_invalid_limits(self):
        with self.assertRaises(ValueError):
            RsiReversion(buy_below=70, exit_above=30)

    def test_warmup(self):
        strategy = RsiReversion(period=14)
        bars = make_bars([100.0] * 14)
        signal = strategy.evaluate(bars, 13)
        self.assertEqual(signal.reason["status"], "WARMUP")

    def test_falling_series_triggers_long(self):
        strategy = RsiReversion(period=14)
        closes = [100.0 - i * 2.0 for i in range(30)]
        signal = strategy.evaluate(make_bars(closes))
        self.assertEqual(signal.action, "LONG")
        self.assertLess(signal.reason["rsi"], 30)

    def test_flat_series_is_flat(self):
        strategy = RsiReversion(period=14)
        closes = [100.0 + (1 if i % 2 else -1) for i in range(30)]
        signal = strategy.evaluate(make_bars(closes))
        self.assertEqual(signal.action, "FLAT")

    def test_overbought_series_can_emit_short(self):
        strategy = RsiReversion(period=14, allow_short=True)
        closes = [100.0 + i * 2.0 for i in range(30)]
        signal = strategy.evaluate(make_bars(closes))
        self.assertEqual(signal.action, "SHORT")
        self.assertGreater(signal.strength, 0)


class TestVolatilityBreakout(unittest.TestCase):
    def test_invalid_params(self):
        with self.assertRaises(ValueError):
            VolatilityBreakout(lookback=1)

    def test_warmup(self):
        strategy = VolatilityBreakout(lookback=10, atr_period=5)
        bars = make_bars([100.0] * 8)
        signal = strategy.evaluate(bars, 7)
        self.assertEqual(signal.reason["status"], "WARMUP")

    def test_breakout_triggers_long(self):
        strategy = VolatilityBreakout(lookback=10, atr_period=5,
                                      atr_multiple=0.0)
        # serie plana e de repente rompe o topo anterior
        closes = [100.0] * 20 + [100.0, 130.0]
        bars = make_bars(closes)
        signal = strategy.evaluate(bars)
        self.assertEqual(signal.action, "LONG")
        self.assertIn("prior_high", signal.reason)

    def test_no_breakout_when_flat(self):
        strategy = VolatilityBreakout(lookback=10, atr_period=5)
        closes = [100.0 + (0.5 if i % 2 else -0.5) for i in range(30)]
        signal = strategy.evaluate(make_bars(closes))
        self.assertEqual(signal.action, "FLAT")

    def test_downside_breakout_can_emit_short(self):
        strategy = VolatilityBreakout(
            lookback=10, atr_period=5, atr_multiple=0.0,
            allow_short=True,
        )
        closes = [100.0] * 20 + [100.0, 70.0]
        signal = strategy.evaluate(make_bars(closes))
        self.assertEqual(signal.action, "SHORT")
        self.assertIn("prior_low", signal.reason)

    def test_index_out_of_range(self):
        strategy = VolatilityBreakout()
        bars = make_bars([100.0] * 30)
        with self.assertRaises(IndexError):
            strategy.evaluate(bars, 999)

    def test_empty_bars(self):
        with self.assertRaises(ValueError):
            VolatilityBreakout().evaluate([])


if __name__ == "__main__":
    unittest.main(verbosity=2)
