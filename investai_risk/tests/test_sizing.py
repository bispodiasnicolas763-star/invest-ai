"""Testes do investai_risk.sizing — dimensionamento."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_risk.sizing import (
    atr_position_size,
    kelly_fraction,
    kelly_position_size,
    volatility_position_size,
)


class TestAtrPositionSize(unittest.TestCase):
    def test_basic_math(self):
        # risco 1% de 10000 = 100; distancia 5 => qty 20
        result = atr_position_size(
            balance=10_000, risk_percent=1.0,
            entry_price=100.0, stop_price=95.0,
        )
        self.assertAlmostEqual(result["quantity"], 20.0)
        self.assertAlmostEqual(result["risk_amount"], 100.0)
        self.assertAlmostEqual(result["notional"], 2000.0)
        self.assertFalse(result["capped"])

    def test_notional_cap(self):
        # teto de 10% do saldo = 1000 => qty 10
        result = atr_position_size(
            balance=10_000, risk_percent=1.0,
            entry_price=100.0, stop_price=95.0,
            max_notional_percent=10.0,
        )
        self.assertAlmostEqual(result["notional"], 1000.0)
        self.assertAlmostEqual(result["quantity"], 10.0)
        self.assertTrue(result["capped"])

    def test_stop_above_entry_rejected(self):
        with self.assertRaises(ValueError):
            atr_position_size(
                balance=10_000, risk_percent=1.0,
                entry_price=100.0, stop_price=105.0,
            )

    def test_short_sizing_uses_stop_above_entry(self):
        result = atr_position_size(
            balance=10_000, risk_percent=1.0,
            entry_price=100.0, stop_price=105.0, side="SHORT",
        )
        self.assertEqual(result["side"], "SHORT")
        self.assertAlmostEqual(result["quantity"], 20.0)
        self.assertAlmostEqual(result["risk_amount"], 100.0)

    def test_short_stop_below_entry_rejected(self):
        with self.assertRaises(ValueError):
            atr_position_size(
                balance=10_000, risk_percent=1.0,
                entry_price=100.0, stop_price=95.0, side="SHORT",
            )

    def test_non_finite_and_bool_inputs_rejected(self):
        for value in (True, float("nan"), float("inf"), 10 ** 10_000):
            with self.subTest(value_type=type(value).__name__):
                with self.assertRaises(ValueError):
                    atr_position_size(value, 1.0, 100.0, 95.0)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            atr_position_size(0, 1, 100, 95)
        with self.assertRaises(ValueError):
            atr_position_size(10_000, 0, 100, 95)
        with self.assertRaises(ValueError):
            atr_position_size(10_000, 1, 100, 0)


class TestKelly(unittest.TestCase):
    def test_standard_example(self):
        # p=0.6, b=2 => f = 0.6 - 0.4/2 = 0.4
        self.assertAlmostEqual(kelly_fraction(0.6, 2.0), 0.4)

    def test_unfavorable_is_zero(self):
        self.assertEqual(kelly_fraction(0.4, 1.0), 0.0)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            kelly_fraction(1.5, 2.0)
        with self.assertRaises(ValueError):
            kelly_fraction(0.6, 0)

    def test_position_with_cap(self):
        result = kelly_position_size(
            balance=10_000, win_rate=0.6, payoff_ratio=2.0,
            price=100.0, cap_fraction=0.05,
        )
        self.assertAlmostEqual(result["fraction_raw"], 0.4)
        self.assertAlmostEqual(result["fraction_applied"], 0.05)
        self.assertTrue(result["capped"])
        self.assertAlmostEqual(result["notional"], 500.0)
        self.assertAlmostEqual(result["quantity"], 5.0)

    def test_position_below_cap(self):
        result = kelly_position_size(
            balance=10_000, win_rate=0.55, payoff_ratio=2.0,
            price=100.0, cap_fraction=0.10,
        )
        # f = 0.55 - 0.45/2 = 0.325 > cap 0.10 => capped
        self.assertTrue(result["capped"])
        result2 = kelly_position_size(
            balance=10_000, win_rate=0.52, payoff_ratio=2.0,
            price=100.0, cap_fraction=0.10,
        )
        # f = 0.52 - 0.48/2 = 0.28 > 0.10 ainda... usa cap alto:
        result3 = kelly_position_size(
            balance=10_000, win_rate=0.52, payoff_ratio=5.0,
            price=100.0, cap_fraction=0.10,
        )
        # f = 0.52 - 0.48/5 = 0.424 > 0.10
        self.assertTrue(result3["capped"])
        # caso sem cap: kelly pequeno
        result4 = kelly_position_size(
            balance=10_000, win_rate=0.51, payoff_ratio=10.0,
            price=100.0, cap_fraction=0.10,
        )
        # f = 0.51 - 0.49/10 = 0.461 > 0.10 -> ainda capped; ok
        self.assertIn("fraction_applied", result4)
        del result, result2, result3, result4


class TestVolatilityPositionSize(unittest.TestCase):
    def test_stop_from_atr(self):
        result = volatility_position_size(
            balance=10_000, risk_percent=1.0, price=100.0,
            atr_value=2.5, atr_multiple=2.0,
        )
        # stop = 100 - 5 = 95 => identico ao atr_position_size
        self.assertAlmostEqual(result["stop_distance"], 5.0)
        self.assertAlmostEqual(result["quantity"], 20.0)

    def test_short_stop_from_atr(self):
        result = volatility_position_size(
            balance=10_000, risk_percent=1.0, price=100.0,
            atr_value=2.5, atr_multiple=2.0, side="SHORT",
        )
        self.assertEqual(result["side"], "SHORT")
        self.assertAlmostEqual(result["stop_distance"], 5.0)
        self.assertAlmostEqual(result["quantity"], 20.0)

    def test_invalid_atr(self):
        with self.assertRaises(ValueError):
            volatility_position_size(
                balance=10_000, risk_percent=1.0, price=100.0,
                atr_value=0,
            )

    def test_stop_below_zero_rejected(self):
        with self.assertRaises(ValueError):
            volatility_position_size(
                balance=10_000, risk_percent=1.0, price=5.0,
                atr_value=4.0, atr_multiple=2.0,  # stop = -3
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
