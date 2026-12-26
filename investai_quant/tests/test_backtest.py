"""Testes do investai_quant — backtester (contas exatas)."""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.contracts import Bar
from investai_quant.backtest import Backtester
from investai_quant.costs import CostModel
from investai_quant.strategies import Signal, Strategy

UTC = timezone.utc
START = datetime(2026, 6, 1, tzinfo=UTC)
ZERO_COST = CostModel(maker_fee=0.0, taker_fee=0.0, slippage=0.0)


class AlwaysLong(Strategy):
    """Estrategia de teste: sempre sugere LONG."""

    name = "always_long"
    min_bars = 1

    def evaluate(self, bars, index=None):
        return Signal("LONG", 50.0, {"status": "OK"})


class LongThenFlat(Strategy):
    """LONG na primeira barra, FLAT depois (stateless via index)."""

    name = "long_then_flat"
    min_bars = 1

    def evaluate(self, bars, index=None):
        i = len(bars) - 1 if index is None else index
        if i == 0:
            return Signal("LONG", 90.0, {"status": "OK"})
        return Signal("FLAT", 90.0, {"status": "OK"})


class ShortThenFlat(Strategy):
    """SHORT na primeira barra, FLAT depois."""

    name = "short_then_flat"
    min_bars = 1

    def evaluate(self, bars, index=None):
        i = len(bars) - 1 if index is None else index
        if i == 0:
            return Signal("SHORT", 90.0, {"status": "OK"})
        return Signal("FLAT", 90.0, {"status": "OK"})


class FirstBarShortOnly(Strategy):
    name = "first_bar_short_only"
    min_bars = 1

    def evaluate(self, bars, index=None):
        i = len(bars) - 1 if index is None else index
        return Signal("SHORT" if i == 0 else "FLAT", 90.0,
                      {"status": "OK"})


class FirstBarOnly(Strategy):
    """LONG somente na barra 0 e nunca mais (isolamento de stop)."""

    name = "first_bar_only"
    min_bars = 1

    def evaluate(self, bars, index=None):
        i = len(bars) - 1 if index is None else index
        if i == 0:
            return Signal("LONG", 90.0, {"status": "OK"})
        return Signal("FLAT", 90.0, {"status": "OK"})


def make_bar(offset_hours, open_, high, low, close, volume=10.0):
    return Bar(
        symbol="TEST",
        timeframe="1h",
        open_time=START + timedelta(hours=offset_hours),
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=volume,
    )


class TestBacktester(unittest.TestCase):
    def test_empty_bars_rejected(self):
        with self.assertRaises(ValueError):
            Backtester(ZERO_COST).run(AlwaysLong(), [])

    def test_invalid_cash(self):
        with self.assertRaises(ValueError):
            Backtester(ZERO_COST, initial_cash=0)

    def test_invalid_stop(self):
        bars = [make_bar(0, 100, 101, 99, 100)]
        with self.assertRaises(ValueError):
            Backtester(ZERO_COST).run(
                AlwaysLong(), bars, stop_percent=150
            )

    def test_duplicate_or_unsorted_bars_rejected(self):
        bars = [
            make_bar(1, 100, 101, 99, 100),
            make_bar(0, 100, 101, 99, 100),
        ]
        with self.assertRaises(ValueError):
            Backtester(ZERO_COST).run(AlwaysLong(), bars)

    def test_mixed_symbols_rejected(self):
        from dataclasses import replace
        bars = [
            make_bar(0, 100, 101, 99, 100),
            replace(make_bar(1, 100, 101, 99, 100), symbol="ETHUSDT"),
        ]
        with self.assertRaises(ValueError):
            Backtester(ZERO_COST).run(AlwaysLong(), bars)

    def test_round_trip_exact_zero_costs(self):
        """Conta exata: sem custos, 100 -> 120 = +20%."""
        bars = [
            make_bar(0, 100, 101, 99, 100),
            make_bar(1, 100, 111, 99, 110),
            make_bar(2, 110, 121, 109, 120),
        ]
        report = Backtester(ZERO_COST, initial_cash=1000.0).run(
            AlwaysLong(), bars, symbol="TEST", timeframe="1h"
        )
        self.assertEqual(len(report.trades), 1)
        trade = report.trades[0]
        self.assertEqual(trade.exit_reason, "END")
        self.assertAlmostEqual(trade.quantity, 10.0)
        self.assertAlmostEqual(report.final_equity, 1200.0)
        self.assertAlmostEqual(
            report.metrics["total_return_percent"], 20.0
        )
        self.assertEqual(len(report.equity_curve), 3)


    def test_does_not_open_position_on_last_bar(self):
        class LastBarOnly(Strategy):
            name = "last_bar_only"
            min_bars = 1

            def evaluate(self, bars, index=None):
                i = len(bars) - 1 if index is None else index
                return Signal("LONG" if i == len(bars) - 1 else "FLAT", 50.0)

        bars = [make_bar(0, 100, 101, 99, 100)]
        report = Backtester(ZERO_COST, 1000.0).run(LastBarOnly(), bars)
        self.assertEqual(report.trades, [])
        self.assertEqual(report.final_equity, 1000.0)

    def test_costs_reduce_final_equity(self):
        bars = [
            make_bar(0, 100, 101, 99, 100),
            make_bar(1, 100, 121, 99, 120),
        ]
        free = Backtester(ZERO_COST, 1000.0).run(AlwaysLong(), bars)
        paid = Backtester(CostModel(), 1000.0).run(AlwaysLong(), bars)
        self.assertLess(paid.final_equity, free.final_equity)
        self.assertGreater(paid.trades[0].fees, 0.0)

    def test_signal_exit(self):
        bars = [
            make_bar(0, 100, 101, 99, 100),
            make_bar(1, 100, 111, 99, 110),
        ]
        report = Backtester(ZERO_COST, 1000.0).run(
            LongThenFlat(), bars
        )
        trade = report.trades[0]
        self.assertEqual(trade.exit_reason, "SIGNAL")
        self.assertAlmostEqual(trade.exit_price, 110.0)
        self.assertAlmostEqual(report.final_equity, 1100.0)

    def test_short_round_trip_profit(self):
        bars = [
            make_bar(0, 100, 101, 99, 100),
            make_bar(1, 80, 81, 79, 80),
        ]
        report = Backtester(ZERO_COST, 1000.0).run(
            ShortThenFlat(), bars
        )
        trade = report.trades[0]
        self.assertEqual(trade.side, "SHORT")
        self.assertAlmostEqual(trade.quantity, 10.0)
        self.assertAlmostEqual(trade.net_pnl, 200.0)
        self.assertAlmostEqual(report.final_equity, 1200.0)

    def test_short_round_trip_loss(self):
        bars = [
            make_bar(0, 100, 101, 99, 100),
            make_bar(1, 120, 121, 119, 120),
        ]
        report = Backtester(ZERO_COST, 1000.0).run(
            ShortThenFlat(), bars
        )
        self.assertEqual(report.trades[0].side, "SHORT")
        self.assertAlmostEqual(report.trades[0].net_pnl, -200.0)
        self.assertAlmostEqual(report.final_equity, 800.0)

    def test_short_stop_and_gap_execute_conservatively(self):
        bars = [
            make_bar(0, 100, 101, 99, 100),
            make_bar(1, 106, 110, 105, 108),
        ]
        report = Backtester(ZERO_COST, 1000.0).run(
            FirstBarShortOnly(), bars, stop_percent=5.0
        )
        trade = report.trades[0]
        self.assertEqual(trade.side, "SHORT")
        self.assertEqual(trade.exit_reason, "STOP")
        self.assertAlmostEqual(trade.exit_price, 106.0)
        self.assertAlmostEqual(trade.net_pnl, -60.0)

    def test_opposite_signal_closes_without_same_bar_reversal(self):
        class FlipSignal(Strategy):
            name = "flip_signal"
            min_bars = 1
            def evaluate(self, bars, index=None):
                i = len(bars) - 1 if index is None else index
                return Signal("LONG" if i == 0 else "SHORT", 50.0)

        bars = [
            make_bar(0, 100, 101, 99, 100),
            make_bar(1, 100, 102, 98, 101),
        ]
        report = Backtester(ZERO_COST, 1000.0).run(FlipSignal(), bars)
        self.assertEqual(len(report.trades), 1)
        self.assertEqual(report.trades[0].side, "LONG")
        self.assertEqual(report.trades[0].exit_reason, "SIGNAL")

    def test_stop_hit_without_gap(self):
        """Barra toca o stop por baixo mas abre acima -> fill no stop."""
        bars = [
            make_bar(0, 100, 101, 99, 100),
            make_bar(1, 99, 100, 94, 96),  # low 94 < stop 95
        ]
        report = Backtester(ZERO_COST, 1000.0).run(
            FirstBarOnly(), bars, stop_percent=5.0
        )
        trade = report.trades[0]
        self.assertEqual(trade.exit_reason, "STOP")
        self.assertAlmostEqual(trade.exit_price, 95.0)  # stop exato
        self.assertEqual(len(report.trades), 1)  # sem reabertura

    def test_stop_gap_fills_at_open(self):
        """Gap abaixo do stop -> conservador: executa na abertura."""
        bars = [
            make_bar(0, 100, 101, 99, 100),
            make_bar(1, 90, 91, 89, 90),  # abriu ABAIXO do stop 95
        ]
        report = Backtester(ZERO_COST, 1000.0).run(
            FirstBarOnly(), bars, stop_percent=5.0
        )
        trade = report.trades[0]
        self.assertEqual(trade.exit_reason, "STOP")
        self.assertAlmostEqual(trade.exit_price, 90.0)  # abertura

    def test_stop_loss_magnitude(self):
        bars = [
            make_bar(0, 100, 101, 99, 100),
            make_bar(1, 99, 100, 94, 96),
        ]
        report = Backtester(ZERO_COST, 1000.0).run(
            FirstBarOnly(), bars, stop_percent=5.0
        )
        trade = report.trades[0]
        # qty 10 * (95-100) = -50
        self.assertAlmostEqual(trade.net_pnl, -50.0)

    def test_equity_is_marked_to_market(self):
        bars = [
            make_bar(0, 100, 101, 99, 100),
            make_bar(1, 100, 130, 99, 130),
        ]
        report = Backtester(ZERO_COST, 1000.0).run(
            AlwaysLong(), bars
        )
        # apos abrir na barra 0, equity barra1 = 10 * 130 = 1300
        self.assertAlmostEqual(report.equity_curve[1][1], 1300.0)

    def test_config_hash_reproducible(self):
        bars = [make_bar(i, 100, 101, 99, 100) for i in range(5)]
        a = Backtester(ZERO_COST, 1000.0).run(AlwaysLong(), bars)
        b = Backtester(ZERO_COST, 1000.0).run(AlwaysLong(), bars)
        self.assertEqual(a.config_hash, b.config_hash)
        c = Backtester(ZERO_COST, 1000.0).run(
            AlwaysLong(), bars, stop_percent=5.0
        )
        self.assertNotEqual(a.config_hash, c.config_hash)

    def test_report_serializable(self):
        import json

        bars = [make_bar(i, 100, 101, 99, 100) for i in range(3)]
        report = Backtester(ZERO_COST, 1000.0).run(AlwaysLong(), bars)
        payload = json.dumps(report.to_dict(), default=str)
        self.assertIn("config_hash", payload)
        self.assertIn("metrics", payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
