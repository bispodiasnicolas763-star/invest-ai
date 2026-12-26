import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.contracts import Bar
from investai_quant.costs import CostModel
from investai_quant.portfolio_backtest import PortfolioBacktester
from investai_quant.strategies import Signal, Strategy

UTC = timezone.utc
START = datetime(2026, 12, 1, tzinfo=UTC)
ZERO_COST = CostModel(maker_fee=0, taker_fee=0, slippage=0)


def make_bars(symbol, closes, highs=None, lows=None):
    highs = highs or [value + 2 for value in closes]
    lows = lows or [value - 2 for value in closes]
    result = []
    for index, (close, high, low) in enumerate(zip(closes, highs, lows)):
        open_price = closes[index - 1] if index else close
        result.append(Bar(
            symbol=symbol, timeframe="1h",
            open_time=START + timedelta(hours=index),
            open=open_price, high=max(high, open_price, close),
            low=min(low, open_price, close), close=close, volume=100,
        ))
    return result


class ScriptedStrategy(Strategy):
    min_bars = 1
    def __init__(self, name, actions, strength=80):
        self.name = name
        self.actions = actions
        self.strength = strength
    def evaluate(self, bars, index=None):
        i = len(bars) - 1 if index is None else index
        action = self.actions[min(i, len(self.actions) - 1)]
        return Signal(action, self.strength, {"status": "TEST"})


class TestPortfolioBacktester(unittest.TestCase):
    def test_shared_cash_opens_multiple_assets_and_closes_them(self):
        data = {
            "AAA": make_bars("AAA", [100, 110]),
            "BBB": make_bars("BBB", [100, 90]),
        }
        strategies = {
            "AAA": ScriptedStrategy("aaa", ["LONG", "FLAT"]),
            "BBB": ScriptedStrategy("bbb", ["LONG", "FLAT"]),
        }
        report = PortfolioBacktester(
            ZERO_COST, 1000, max_position_pct=50, max_positions=2,
        ).run(strategies, data)
        self.assertEqual(len(report.trades), 2)
        self.assertEqual({trade.symbol for trade in report.trades}, {"AAA", "BBB"})
        self.assertAlmostEqual(sum(t.quantity * t.entry_price for t in report.trades), 1000)
        self.assertAlmostEqual(report.final_equity, 1000)

    def test_single_asset_respects_position_cap_and_shared_cash_reserve(self):
        data = {"AAA": make_bars("AAA", [100, 120])}
        strategies = {"AAA": ScriptedStrategy("aaa", ["LONG", "FLAT"])}
        report = PortfolioBacktester(
            ZERO_COST, 1000, max_position_pct=25, max_positions=4,
        ).run(strategies, data)
        self.assertAlmostEqual(report.trades[0].quantity * 100, 250)
        self.assertAlmostEqual(report.final_equity, 1050)

    def test_candidate_priority_and_max_positions_are_deterministic(self):
        data = {name: make_bars(name, [100, 100]) for name in ("AAA", "BBB", "CCC")}
        strategies = {
            "AAA": ScriptedStrategy("aaa", ["LONG", "FLAT"], 50),
            "BBB": ScriptedStrategy("bbb", ["LONG", "FLAT"], 90),
            "CCC": ScriptedStrategy("ccc", ["LONG", "FLAT"], 70),
        }
        report = PortfolioBacktester(
            ZERO_COST, 1000, max_position_pct=40, max_positions=2,
        ).run(strategies, data)
        self.assertEqual({t.symbol for t in report.trades}, {"BBB", "CCC"})

    def test_gross_exposure_cap_limits_all_positions_together(self):
        data = {name: make_bars(name, [100, 100])
                for name in ("AAA", "BBB", "CCC")}
        strategies = {
            name: ScriptedStrategy(name.lower(), ["LONG", "FLAT"])
            for name in data
        }
        report = PortfolioBacktester(
            ZERO_COST, 1000, max_position_pct=50,
            max_gross_exposure_pct=60, max_positions=4,
        ).run(strategies, data)
        gross = sum(t.quantity * t.entry_price for t in report.trades)
        self.assertAlmostEqual(gross, 600, places=6)
        self.assertEqual(report.max_gross_exposure_pct, 60)

    def test_market_ending_earlier_is_closed_on_its_last_bar(self):
        data = {
            "AAA": make_bars("AAA", [100, 101, 102]),
            "BBB": make_bars("BBB", [100, 105]),
        }
        strategies = {
            "AAA": ScriptedStrategy("aaa", ["FLAT", "FLAT", "FLAT"]),
            "BBB": ScriptedStrategy("bbb", ["LONG", "LONG"]),
        }
        report = PortfolioBacktester(
            ZERO_COST, 1000, max_position_pct=30, max_positions=2,
        ).run(strategies, data)
        trade = next(t for t in report.trades if t.symbol == "BBB")
        self.assertEqual(trade.exit_reason, "END")
        self.assertEqual(trade.exit_time, START + timedelta(hours=1))

    def test_costs_are_charged_on_both_sides(self):
        costs = CostModel(maker_fee=0.01, taker_fee=0.01, slippage=0.01)
        data = {"AAA": make_bars("AAA", [100, 100])}
        strategies = {"AAA": ScriptedStrategy("aaa", ["LONG", "FLAT"])}
        report = PortfolioBacktester(
            costs, 1000, max_position_pct=50,
        ).run(strategies, data)
        self.assertGreater(report.trades[0].fees, 0)
        self.assertLess(report.final_equity, 1000)

    def test_short_uses_shared_collateral_and_records_direction(self):
        data = {"AAA": make_bars("AAA", [100, 80])}
        strategies = {"AAA": ScriptedStrategy("aaa", ["SHORT", "FLAT"])}
        report = PortfolioBacktester(
            ZERO_COST, 1000, max_position_pct=50,
        ).run(strategies, data)
        self.assertEqual(report.trades[0].side, "SHORT")
        self.assertAlmostEqual(report.trades[0].net_pnl, 100)
        self.assertAlmostEqual(report.final_equity, 1100)

    def test_stop_executes_before_signal(self):
        data = {"AAA": make_bars("AAA", [100, 90], highs=[102, 92], lows=[98, 88])}
        strategies = {"AAA": ScriptedStrategy("aaa", ["LONG", "LONG"])}
        report = PortfolioBacktester(
            ZERO_COST, 1000, max_position_pct=50,
        ).run(strategies, data, stop_percent=5)
        self.assertEqual(report.trades[0].exit_reason, "STOP")
        self.assertAlmostEqual(report.trades[0].exit_price, 95)

    def test_asynchronous_timestamps_mark_other_asset_at_last_close(self):
        aaa = make_bars("AAA", [100, 110, 120])
        bbb = [make_bars("BBB", [100, 105])[0],
               Bar("BBB", "1h", START + timedelta(hours=2),
                   105, 107, 103, 106, 100)]
        data = {"AAA": aaa, "BBB": bbb}
        strategies = {
            "AAA": ScriptedStrategy("aaa", ["LONG", "FLAT", "FLAT"]),
            "BBB": ScriptedStrategy("bbb", ["LONG", "FLAT"]),
        }
        report = PortfolioBacktester(
            ZERO_COST, 1000, max_position_pct=30, max_positions=2,
        ).run(strategies, data)
        self.assertEqual(len(report.equity_curve), 3)
        self.assertEqual(report.equity_curve[-1][0], START + timedelta(hours=2))
        self.assertTrue(all(value > 0 for _, value in report.equity_curve))

    def test_rejects_mixed_timeframes_and_key_mismatch(self):
        bars = make_bars("AAA", [100, 101])
        mixed = [bars[0], Bar("AAA", "5m", bars[1].open_time,
                             100, 102, 99, 101, 10)]
        strategy = {"AAA": ScriptedStrategy("aaa", ["FLAT"])}
        with self.assertRaises(ValueError):
            PortfolioBacktester().run(strategy, {"AAA": mixed})
        with self.assertRaises(ValueError):
            PortfolioBacktester().run(strategy, {"BBB": bars})

    def test_rejects_non_finite_or_out_of_range_signal_strength(self):
        class BadStrength(Strategy):
            name = "bad_strength"
            min_bars = 1
            def evaluate(self, bars, index=None):
                return Signal("LONG", float("nan"))
        data = {"AAA": make_bars("AAA", [100, 101])}
        with self.assertRaises(ValueError):
            PortfolioBacktester(ZERO_COST, 1000).run(
                {"AAA": BadStrength()}, data
            )

    def test_rejects_invalid_portfolio_limits(self):
        for kwargs in (
            {"max_position_pct": 0}, {"max_position_pct": 101},
            {"max_gross_exposure_pct": 0}, {"max_gross_exposure_pct": 101},
            {"max_positions": 0}, {"max_positions": True},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                PortfolioBacktester(**kwargs)

    def test_report_is_serializable_and_has_config_hash(self):
        data = {"AAA": make_bars("AAA", [100, 100])}
        strategies = {"AAA": ScriptedStrategy("aaa", ["LONG", "FLAT"])}
        report = PortfolioBacktester(ZERO_COST, 1000).run(strategies, data)
        payload = report.to_dict()
        self.assertTrue(payload["config_hash"])
        self.assertEqual(payload["symbols"], ["AAA"])
        self.assertIn("metrics", payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
