import math
import unittest
from types import SimpleNamespace

from investai_risk import PortfolioStressTester


class TestPortfolioStressTester(unittest.TestCase):
    def setUp(self):
        self.tester = PortfolioStressTester()

    def test_long_loss_and_short_gain_under_price_drop(self):
        positions = [
            {"asset": "BTCUSDT", "side": "LONG", "entry_price": 100, "quantity": 2},
            SimpleNamespace(symbol="ETHUSDT", side="SHORT", entry_price=50, quantity=4),
        ]
        report = self.tester.run(
            positions,
            {"risk_off": {"*": -0.10}},
            capital=1000,
        )
        result = report.results[0]
        self.assertAlmostEqual(result.pnl, -20 + 20)
        self.assertAlmostEqual(result.stressed_equity, 1000)
        self.assertFalse(result.capital_breached)
        self.assertEqual(dict(result.symbol_pnl), {"BTCUSDT": -20, "ETHUSDT": 20})

    def test_symbol_shock_overrides_wildcard(self):
        report = self.tester.run(
            [{"symbol": "BTCUSDT", "side": "LONG", "entry_price": 100, "quantity": 1}],
            {"mixed": {"*": -0.1, "BTCUSDT": -0.25}},
            1000,
        )
        self.assertAlmostEqual(report.results[0].pnl, -25)

    def test_missing_symbol_shock_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "sem choque"):
            self.tester.run(
                [{"symbol": "BTCUSDT", "side": "LONG", "entry_price": 100, "quantity": 1}],
                {"scenario": {"ETHUSDT": -0.2}}, 1000,
            )

    def test_100_percent_drop_is_allowed_but_below_is_not(self):
        base = [{"symbol": "BTC", "side": "LONG", "entry_price": 100, "quantity": 1}]
        result = self.tester.run(base, {"wipeout": {"BTC": -1.0}}, 1000).results[0]
        self.assertEqual(result.pnl, -100)
        with self.assertRaises(ValueError):
            self.tester.run(base, {"invalid": {"BTC": -1.00001}}, 1000)

    def test_empty_positions_produce_zero_pnl(self):
        report = self.tester.run([], {"crash": {"*": -0.8}}, 500)
        self.assertEqual(report.position_count, 0)
        self.assertEqual(report.results[0].pnl, 0)

    def test_multiple_scenarios_are_independent(self):
        position = [{"symbol": "A", "side": "LONG", "entry_price": 10, "quantity": 2}]
        report = self.tester.run(position, {"down": {"A": -0.1}, "up": {"A": 0.2}}, 100)
        self.assertEqual([r.pnl for r in report.results], [-2, 4])

    def test_capital_breach_is_reported(self):
        report = self.tester.run(
            [{"symbol": "A", "side": "LONG", "entry_price": 100, "quantity": 2}],
            {"catastrophic": {"A": -1.0}}, 100,
        )
        result = report.results[0]
        self.assertEqual(result.stressed_equity, -100)
        self.assertTrue(result.capital_breached)

    def test_zero_equity_counts_as_capital_breach(self):
        report = self.tester.run(
            [{"symbol": "A", "side": "LONG", "entry_price": 100, "quantity": 1}],
            {"wipeout": {"A": -1.0}}, 100,
        )
        self.assertEqual(report.results[0].stressed_equity, 0)
        self.assertTrue(report.results[0].capital_breached)

    def test_short_upside_loss(self):
        report = self.tester.run(
            [{"symbol": "A", "side": "SHORT", "entry_price": 100, "quantity": 1}],
            {"squeeze": {"A": 2.0}}, 500,
        )
        self.assertEqual(report.results[0].pnl, -200)

    def test_rejects_missing_shocks_and_bad_scenario_name(self):
        position = [{"symbol": "A", "side": "LONG", "entry_price": 10, "quantity": 1}]
        with self.assertRaises(ValueError):
            self.tester.run(position, {}, 100)
        with self.assertRaises(ValueError):
            self.tester.run(position, {"": {"A": 0}}, 100)
        with self.assertRaises(ValueError):
            self.tester.run(position, {"x": {}}, 100)

    def test_rejects_invalid_positions(self):
        bad_positions = [
            {"symbol": "", "side": "LONG", "entry_price": 1, "quantity": 1},
            {"symbol": "A", "side": "BUY", "entry_price": 1, "quantity": 1},
            {"symbol": "A", "side": "LONG", "entry_price": 0, "quantity": 1},
            {"symbol": "A", "side": "LONG", "entry_price": 1, "quantity": 0},
            {"symbol": "A", "side": "LONG", "entry_price": True, "quantity": 1},
            {"symbol": "A", "side": "LONG", "entry_price": float("nan"), "quantity": 1},
            {"symbol": "A", "side": "LONG", "entry_price": 1e308, "quantity": 1e308},
        ]
        for position in bad_positions:
            with self.subTest(position=position), self.assertRaises(ValueError):
                self.tester.run([position], {"x": {"*": 0}}, 100)

    def test_rejects_invalid_scenarios_and_capital(self):
        position = [{"symbol": "A", "side": "LONG", "entry_price": 10, "quantity": 1}]
        for capital in (0, -1, True, float("inf"), 10**10000):
            with self.subTest(capital_type=type(capital).__name__), self.assertRaises(ValueError):
                self.tester.run(position, {"x": {"*": 0}}, capital)
        for shock in (True, float("nan"), float("inf"), "-0.1"):
            with self.subTest(shock=shock), self.assertRaises(ValueError):
                self.tester.run(position, {"x": {"*": shock}}, 100)

    def test_duplicate_normalized_symbols_rejected(self):
        position = [{"symbol": "A", "side": "LONG", "entry_price": 10, "quantity": 1}]
        with self.assertRaisesRegex(ValueError, "duplicado"):
            self.tester.run(position, {"x": {"a": -0.1, "A": -0.2}}, 100)

    def test_result_is_immutable(self):
        result = self.tester.run([], {"x": {"*": 0}}, 100).results[0]
        with self.assertRaises(Exception):
            result.pnl = 10


if __name__ == "__main__":
    unittest.main()
