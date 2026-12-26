"""Testes do investai_quant — metricas e custos."""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.errors import ContractError
from investai_quant.costs import CostModel
from investai_quant.metrics import (
    annualized_volatility,
    bars_per_year_ms,
    cagr,
    compute_metrics,
    expectancy,
    max_drawdown,
    profit_factor,
    returns_from_equity,
    sharpe_ratio,
    sortino_ratio,
    total_return,
    win_rate,
)

UTC = timezone.utc


class TestCostModel(unittest.TestCase):
    def test_defaults_match_simulation_engine(self):
        """Mesmas premissas do SimulationEngine legado (0.1% / 0.05%)."""
        model = CostModel()
        self.assertEqual(model.maker_fee, 0.001)
        self.assertEqual(model.taker_fee, 0.001)
        self.assertEqual(model.slippage, 0.0005)

    def test_immutable(self):
        model = CostModel()
        with self.assertRaises(Exception):
            model.slippage = 0.5

    def test_negative_values_rejected(self):
        with self.assertRaises(ValueError):
            CostModel(maker_fee=-0.001)
        with self.assertRaises(ValueError):
            CostModel(slippage=-1)

    def test_non_finite_bool_and_huge_parameters_rejected(self):
        for kwargs in (
            {"maker_fee": float("nan")},
            {"taker_fee": float("inf")},
            {"slippage": True},
            {"min_fee": 10 ** 10_000},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    CostModel(**kwargs)

    def test_non_finite_notional_rejected(self):
        for value in (float("nan"), float("inf"), True, 10 ** 10_000):
            with self.subTest(value_type=type(value).__name__):
                with self.assertRaises(ValueError):
                    CostModel().fee(value)

    def test_absurd_rates_rejected(self):
        with self.assertRaises(ValueError):
            CostModel(maker_fee=0.2)
        with self.assertRaises(ValueError):
            CostModel(slippage=0.5)

    def test_fee(self):
        model = CostModel(maker_fee=0.001, taker_fee=0.002)
        self.assertAlmostEqual(model.fee(10_000), 10.0)
        self.assertAlmostEqual(
            model.fee(10_000, aggressive=True), 20.0
        )

    def test_min_fee(self):
        model = CostModel(maker_fee=0.001, min_fee=1.5)
        self.assertEqual(model.fee(100), 1.5)  # 0.1 < 1.5

    def test_round_trip_cost(self):
        model = CostModel(maker_fee=0.001, slippage=0.0005)
        expected = 2 * (10_000 * 0.001 + 10_000 * 0.0005)
        self.assertAlmostEqual(model.round_trip_cost(10_000), expected)

    def test_effective_prices(self):
        model = CostModel(slippage=0.01)
        self.assertAlmostEqual(model.effective_buy_price(100), 101.0)
        self.assertAlmostEqual(model.effective_sell_price(100), 99.0)

    def test_to_dict(self):
        payload = CostModel().to_dict()
        self.assertEqual(payload["maker_fee"], 0.001)


class TestBasicMetrics(unittest.TestCase):
    def test_total_return(self):
        self.assertAlmostEqual(total_return(1200, 1000), 0.2)

    def test_total_return_invalid(self):
        with self.assertRaises(ValueError):
            total_return(1200, 0)

    def test_cagr(self):
        self.assertAlmostEqual(cagr(2000, 1000, 1.0), 1.0)
        self.assertIsNone(cagr(2000, 1000, 0))

    def test_max_drawdown_known(self):
        result = max_drawdown([100, 120, 60, 90])
        self.assertAlmostEqual(result["percent"], 50.0)
        self.assertEqual(result["peak_index"], 1)
        self.assertEqual(result["trough_index"], 2)

    def test_max_drawdown_monotonic(self):
        self.assertAlmostEqual(
            max_drawdown([100, 90, 80, 70])["percent"], 30.0
        )

    def test_max_drawdown_empty(self):
        self.assertEqual(max_drawdown([])["percent"], 0.0)

    def test_returns_from_equity(self):
        returns = returns_from_equity([100, 110, 99])
        self.assertAlmostEqual(returns[0], 0.1)
        self.assertAlmostEqual(returns[1], -0.1)

    def test_sharpe_zero_volatility(self):
        self.assertEqual(sharpe_ratio([0.01] * 50, 8760), 0.0)

    def test_sharpe_empty(self):
        self.assertIsNone(sharpe_ratio([], 8760))

    def test_sharpe_positive_for_positive_returns(self):
        value = sharpe_ratio([0.01, 0.02, 0.015, 0.012], 8760)
        self.assertGreater(value, 0)

    def test_sortino_without_downside_is_none(self):
        self.assertIsNone(sortino_ratio([0.01, 0.02], 8760))

    def test_sortino_with_downside(self):
        value = sortino_ratio([0.02, -0.01, 0.015, -0.005], 8760)
        self.assertIsNotNone(value)

    def test_annualized_volatility(self):
        value = annualized_volatility([0.01, -0.01] * 100, 8760)
        self.assertGreater(value, 0)

    def test_bars_per_year(self):
        self.assertEqual(bars_per_year_ms(3_600_000), 8760)
        self.assertEqual(bars_per_year_ms(86_400_000), 365)
        with self.assertRaises(ValueError):
            bars_per_year_ms(0)

    def test_metrics_reject_non_finite_and_boolean_inputs(self):
        for bad in (float("nan"), float("inf"), True, 10 ** 10_000):
            with self.subTest(bad_type=type(bad).__name__):
                with self.assertRaises(ValueError):
                    total_return(bad, 1000.0)
                with self.assertRaises(ValueError):
                    cagr(1000.0, 1000.0, bad)
                with self.assertRaises(ValueError):
                    max_drawdown([100.0, bad])
                with self.assertRaises(ValueError):
                    sharpe_ratio([0.01, bad], 365)

    def test_annualization_requires_positive_integer(self):
        for bad in (0, -1, True, 365.0):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    sharpe_ratio([0.01, -0.01], bad)
        for bad in (0, -1, True, 1000.5):
            with self.subTest(step_ms=bad):
                with self.assertRaises(ValueError):
                    bars_per_year_ms(bad)

    def test_trade_metrics_reject_non_finite_pnl(self):
        for bad in (float("nan"), float("inf"), True, 10 ** 10_000):
            with self.subTest(bad_type=type(bad).__name__):
                with self.assertRaises(ValueError):
                    expectancy([SimpleNamespace(net_pnl=bad)])
                with self.assertRaises(ValueError):
                    profit_factor([SimpleNamespace(net_pnl=bad)])

    def test_compute_metrics_rejects_invalid_equity(self):
        with self.assertRaises(ValueError):
            compute_metrics([], [1000.0, float("nan")], 1000.0, "1h")


class TestTradeMetrics(unittest.TestCase):
    def _trade(self, pnl):
        return SimpleNamespace(net_pnl=pnl)

    def test_profit_factor(self):
        trades = [self._trade(50), self._trade(-25), self._trade(10)]
        self.assertAlmostEqual(profit_factor(trades), 60 / 25)

    def test_profit_factor_without_losses(self):
        trades = [self._trade(50), self._trade(10)]
        self.assertIsNone(profit_factor(trades))

    def test_win_rate(self):
        trades = [self._trade(50), self._trade(-25), self._trade(10)]
        self.assertAlmostEqual(win_rate(trades), 2 / 3)

    def test_win_rate_empty(self):
        self.assertIsNone(win_rate([]))

    def test_expectancy(self):
        trades = [self._trade(50), self._trade(-25)]
        self.assertAlmostEqual(expectancy(trades), 12.5)

    def test_expectancy_empty(self):
        self.assertIsNone(expectancy([]))


class TestComputeMetrics(unittest.TestCase):
    def test_all_keys_present(self):
        equity = [1000, 1050, 1020, 1100]
        trades = [self_t := SimpleNamespace(net_pnl=50.0)]
        metrics = compute_metrics(trades, equity, 1000.0, "1h")
        for key in (
            "initial_cash", "final_equity", "total_return_percent",
            "cagr", "max_drawdown_percent", "sharpe", "sortino",
            "annualized_volatility", "profit_factor", "win_rate",
            "expectancy", "trade_count", "bars", "bars_per_year",
        ):
            self.assertIn(key, metrics)
        self.assertEqual(metrics["trade_count"], 1)
        self.assertAlmostEqual(metrics["total_return_percent"], 10.0)

    def test_invalid_timeframe(self):
        with self.assertRaises(ContractError):
            compute_metrics([], [1000], 1000.0, "9m")

    def test_empty_equity(self):
        metrics = compute_metrics([], [], 1000.0, "1h")
        self.assertEqual(metrics["final_equity"], 1000.0)
        self.assertEqual(metrics["trade_count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
