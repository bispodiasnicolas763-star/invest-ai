import tempfile
import unittest
from pathlib import Path

from simulation.engine import SimulationEngine, SimulationError


class TestSimulationEngine(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "simulation_test.db"

        self.engine = SimulationEngine(
            database_path=self.db_path,
            initial_balance=1000.0,
            account_name="test_account",
            fee_rate=0.001,
            slippage_rate=0.0005,
            max_exposure_pct=100.0,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def authorized_open(
        self,
        engine,
        asset,
        side,
        quantity,
        market_price,
        stop_price=None,
        **kwargs,
    ):
        """Abre pelo fluxo autorizado (Risk Gate) exigido pelo motor."""
        if stop_price is None:
            factor = 0.99 if side == "LONG" else 1.01
            stop_price = market_price * factor

        authorization = engine.risk_manager.issue_authorization(
            asset=asset,
            side=side,
            entry=market_price,
            stop=stop_price,
            quantity=quantity,
        )

        return engine.open_position(
            asset,
            side,
            quantity,
            market_price,
            stop_price=stop_price,
            authorization=authorization,
            **kwargs,
        )

    def test_account_initialization(self):
        account = self.engine.get_account()

        self.assertEqual(account["name"], "test_account")
        self.assertEqual(account["initial_balance"], 1000.0)
        self.assertAlmostEqual(account["cash_balance"], 1000.0)
        self.assertEqual(account["open_positions"], 0)
        self.assertEqual(account["execution"], "DISABLED")

    def test_open_long_position(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 100
        )

        self.assertEqual(position["side"], "LONG")
        self.assertEqual(position["status"], "OPEN")
        self.assertAlmostEqual(position["entry_price"], 100.05)
        self.assertAlmostEqual(position["entry_notional"], 100.05)
        self.assertAlmostEqual(position["entry_fee"], 0.10005)

    def test_open_short_position(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "SHORT", 1, 100
        )

        self.assertEqual(position["side"], "SHORT")
        self.assertAlmostEqual(position["entry_price"], 99.95)

    def test_close_long_with_profit(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 100
        )

        closed = self.engine.close_position(
            position["id"], 110
        )

        self.assertEqual(closed["status"], "CLOSED")
        self.assertGreater(closed["gross_pnl"], 0)
        self.assertGreater(closed["net_pnl"], 0)
        self.assertAlmostEqual(
            closed["net_pnl"], 9.685005, places=5
        )

    def test_close_short_with_profit(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "SHORT", 1, 100
        )

        closed = self.engine.close_position(
            position["id"], 90
        )

        self.assertEqual(closed["status"], "CLOSED")
        self.assertGreater(closed["gross_pnl"], 0)
        self.assertGreater(closed["net_pnl"], 0)
        self.assertAlmostEqual(
            closed["net_pnl"], 9.715005, places=5
        )

    def test_close_long_with_loss(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 100
        )

        closed = self.engine.close_position(
            position["id"], 90
        )

        self.assertEqual(closed["status"], "CLOSED")
        self.assertLess(closed["gross_pnl"], 0)
        self.assertLess(closed["net_pnl"], 0)

    def test_exposure_limit(self):
        limited_engine = SimulationEngine(
            database_path=self.db_path,
            initial_balance=1000,
            account_name="limited",
            fee_rate=0,
            slippage_rate=0,
            max_exposure_pct=50,
        )

        self.authorized_open(limited_engine, 
            "BTCUSDT", "LONG", 1, 100
        )

        with self.assertRaises(SimulationError):
            self.authorized_open(limited_engine, 
                "ETHUSDT", "LONG", 2, 100
            )

    def test_insufficient_balance(self):
        with self.assertRaises(SimulationError):
            self.authorized_open(self.engine, 
                "BTCUSDT", "LONG", 20, 100
            )

    def test_invalid_side(self):
        with self.assertRaises(ValueError):
            self.engine.open_position(
                "BTCUSDT", "BUY", 1, 100
            )

    def test_invalid_values(self):
        invalid_values = [
            (0, 100),
            (-1, 100),
            (1, 0),
            (1, -100),
            (True, 100),
            (1, float("nan")),
            (1, float("inf")),
        ]

        for quantity, price in invalid_values:
            with self.subTest(quantity=quantity, price=price):
                with self.assertRaises(ValueError):
                    self.engine.open_position(
                        "BTCUSDT", "LONG", quantity, price
                    )

    def test_cannot_close_position_twice(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 100
        )

        self.engine.close_position(position["id"], 110)

        with self.assertRaises(SimulationError):
            self.engine.close_position(position["id"], 120)

    def test_persistence(self):
        self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 100
        )

        second_engine = SimulationEngine(
            database_path=self.db_path,
            initial_balance=1000,
            account_name="test_account",
        )

        self.assertEqual(
            len(second_engine.list_open_positions()), 1
        )

    def test_initial_balance_cannot_be_changed(self):
        with self.assertRaises(SimulationError):
            SimulationEngine(
                database_path=self.db_path,
                initial_balance=2000,
                account_name="test_account",
            )


    def test_mark_to_market_long(self):
        position = self.authorized_open(self.engine, "BTCUSDT", "LONG", 1, 100)
        result = self.engine.get_account_valuation({"BTCUSDT": 110})
        self.assertEqual(result["positions"][0]["position_id"], position["id"])
        self.assertGreater(result["unrealized_gross_pnl"], 0)
        self.assertGreater(result["unrealized_net_pnl"], 0)
        self.assertAlmostEqual(result["equity"], result["equity_reconciliation"], places=8)

    def test_mark_to_market_short(self):
        self.authorized_open(self.engine, "BTCUSDT", "SHORT", 1, 100)
        result = self.engine.get_account_valuation({"BTCUSDT": 90})
        self.assertGreater(result["unrealized_gross_pnl"], 0)
        self.assertGreater(result["unrealized_net_pnl"], 0)
        self.assertAlmostEqual(result["equity"], result["equity_reconciliation"], places=8)

    def test_mark_to_market_loss(self):
        self.authorized_open(self.engine, "BTCUSDT", "LONG", 1, 100)
        result = self.engine.get_account_valuation({"BTCUSDT": 90})
        self.assertLess(result["unrealized_gross_pnl"], 0)
        self.assertLess(result["unrealized_net_pnl"], 0)

    def test_mark_to_market_missing_price(self):
        self.authorized_open(self.engine, "BTCUSDT", "LONG", 1, 100)
        with self.assertRaises(SimulationError):
            self.engine.get_account_valuation({})

    def test_mark_to_market_invalid_prices(self):
        for price in [0, -1, True, float("nan"), float("inf"), float("-inf")]:
            with self.subTest(price=price):
                with self.assertRaises(ValueError):
                    self.engine.get_account_valuation({"BTCUSDT": price})

    def test_mark_to_market_without_open_positions(self):
        result = self.engine.get_account_valuation({})
        self.assertAlmostEqual(result["equity"], 1000.0)
        self.assertEqual(result["open_positions"], 0)
        self.assertEqual(result["closed_positions"], 0)

    def test_mark_to_market_after_realized_trade(self):
        position = self.authorized_open(self.engine, "BTCUSDT", "LONG", 1, 100)
        closed = self.engine.close_position(position["id"], 110)
        result = self.engine.get_account_valuation({})
        self.assertAlmostEqual(result["realized_net_pnl"], closed["net_pnl"])
        self.assertAlmostEqual(result["equity"], 1000.0 + closed["net_pnl"], places=7)

    def test_mark_to_market_preserves_get_account(self):
        self.authorized_open(self.engine, "BTCUSDT", "LONG", 1, 100)
        before = self.engine.get_account()
        self.engine.get_account_valuation({"BTCUSDT": 120})
        after = self.engine.get_account()
        self.assertEqual(before, after)

    def test_mark_to_market_multiple_positions(self):
        self.authorized_open(self.engine, "BTCUSDT", "LONG", 1, 100)
        self.authorized_open(self.engine, "ETHUSDT", "SHORT", 0.5, 100)
        result = self.engine.get_account_valuation({
            "btcusdt": 110,
            "ETHUSDT": 90,
        })
        self.assertEqual(result["open_positions"], 2)
        self.assertEqual(len(result["positions"]), 2)
        self.assertAlmostEqual(result["equity"], result["equity_reconciliation"], places=8)

    def test_mark_to_market_rejects_duplicate_normalized_assets(self):
        with self.assertRaises(ValueError):
            self.engine.get_account_valuation({
                "BTCUSDT": 100,
                "btcusdt": 101,
            })

    def test_drawdown_without_snapshots(self):
        result = self.engine.get_drawdown()
        self.assertEqual(result["current_equity"], 1000.0)
        self.assertEqual(result["peak_equity"], 1000.0)
        self.assertEqual(result["drawdown_pct"], 0.0)
        self.assertFalse(result["snapshot_exists"])

    def test_equity_snapshot_creation(self):
        snapshot = self.engine.record_equity_snapshot({})
        self.assertAlmostEqual(snapshot["equity"], 1000.0)
        self.assertAlmostEqual(snapshot["peak_equity"], 1000.0)
        self.assertEqual(snapshot["drawdown_pct"], 0.0)

    def test_drawdown_after_equity_loss(self):
        self.authorized_open(self.engine, "BTCUSDT", "LONG", 1, 100)
        self.engine.record_equity_snapshot({"BTCUSDT": 120})
        self.engine.record_equity_snapshot({"BTCUSDT": 90})

        result = self.engine.get_drawdown()
        self.assertGreater(result["peak_equity"], result["current_equity"])
        self.assertGreater(result["drawdown_amount"], 0)
        self.assertGreater(result["drawdown_pct"], 0)

    def test_drawdown_resets_at_new_peak(self):
        self.authorized_open(self.engine, "BTCUSDT", "LONG", 1, 100)
        self.engine.record_equity_snapshot({"BTCUSDT": 120})
        self.engine.record_equity_snapshot({"BTCUSDT": 90})
        self.engine.record_equity_snapshot({"BTCUSDT": 130})

        result = self.engine.get_drawdown()
        self.assertEqual(result["drawdown_amount"], 0.0)
        self.assertEqual(result["drawdown_pct"], 0.0)
        self.assertEqual(result["peak_equity"], result["current_equity"])

    def test_equity_snapshot_persistence(self):
        self.engine.record_equity_snapshot({})
        reopened = SimulationEngine(
            database_path=self.db_path,
            initial_balance=1000.0,
            account_name="test_account",
            fee_rate=0.001,
            slippage_rate=0.0005,
            max_exposure_pct=100.0,
        )
        history = reopened.get_equity_history()
        self.assertEqual(len(history), 1)
        self.assertAlmostEqual(history[0]["equity"], 1000.0)

    def test_equity_snapshot_account_isolation(self):
        other = SimulationEngine(
            database_path=self.db_path,
            initial_balance=500.0,
            account_name="other_account",
        )
        other.record_equity_snapshot({})

        self.assertEqual(self.engine.get_equity_history(), [])
        self.assertEqual(len(other.get_equity_history()), 1)

    def test_equity_history_limit(self):
        for _ in range(3):
            self.engine.record_equity_snapshot({})

        history = self.engine.get_equity_history(limit=2)
        self.assertEqual(len(history), 2)
        self.assertLess(history[0]["id"], history[1]["id"])

    def test_equity_history_invalid_limit(self):
        for limit in [0, -1, 10001, True, 1.5, "2"]:
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    self.engine.get_equity_history(limit=limit)

    def test_snapshot_missing_market_price_does_not_record(self):
        self.authorized_open(self.engine, "BTCUSDT", "LONG", 1, 100)

        with self.assertRaises(SimulationError):
            self.engine.record_equity_snapshot({})

        self.assertEqual(self.engine.get_equity_history(), [])

if __name__ == "__main__":
    unittest.main()
