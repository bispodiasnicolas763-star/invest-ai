import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from simulation.engine import SimulationEngine, SimulationError


class TestSimulationStops(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "stops.db"
        self.engine = SimulationEngine(
            database_path=self.db_path,
            initial_balance=1000,
            account_name="stop_test",
            fee_rate=0,
            slippage_rate=0,
            max_exposure_pct=100,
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

    def test_long_stop_triggers(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 100, stop_price=95
        )
        result = self.engine.monitor_stops({"BTCUSDT": 94})

        self.assertEqual(result["closed_count"], 1)
        self.assertEqual(
            self.engine.get_position(position["id"])["status"],
            "CLOSED",
        )

    def test_short_stop_triggers(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "SHORT", 1, 100, stop_price=105
        )
        result = self.engine.monitor_stops({"BTCUSDT": 106})

        self.assertEqual(result["closed_count"], 1)
        self.assertEqual(
            self.engine.get_position(position["id"])["status"],
            "CLOSED",
        )

    def test_stop_not_triggered(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 100, stop_price=95
        )
        result = self.engine.monitor_stops({"BTCUSDT": 96})

        self.assertEqual(result["closed_count"], 0)
        self.assertEqual(
            self.engine.get_position(position["id"])["status"],
            "OPEN",
        )

    def test_stop_persists_after_restart(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 1, stop_price=0.9
        )

        restarted = SimulationEngine(
            database_path=self.db_path,
            initial_balance=1000,
            account_name="stop_test",
            fee_rate=0,
            slippage_rate=0,
            max_exposure_pct=100,
        )

        saved = restarted.get_position(position["id"])
        self.assertAlmostEqual(saved["stop_price"], 0.9)

    def test_invalid_long_stop_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.open_position(
                "BTCUSDT", "LONG", 1, 100, stop_price=101
            )

    def test_invalid_short_stop_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.open_position(
                "BTCUSDT", "SHORT", 1, 100, stop_price=99
            )

    def test_positions_without_stop_are_reported(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 100
        )
        # Posicao legada sem stop: fixture de dados (nao usa o gate).
        with self.engine._connect() as db:
            db.execute(
                "UPDATE sim_positions SET stop_price = NULL "
                "WHERE id = ?",
                (position["id"],),
            )
        result = self.engine.monitor_stops({"BTCUSDT": 80})

        self.assertIn(position["id"], result["unprotected"])
        self.assertEqual(result["closed_count"], 0)
        self.assertEqual(
            self.engine.get_position(position["id"])["status"],
            "OPEN",
        )

    def test_existing_position_can_receive_stop(self):
        position = self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 100
        )
        # Simula uma posicao legada sem stop; pode receber protecao inicial.
        with self.engine._connect() as db:
            db.execute(
                "UPDATE sim_positions SET stop_price = NULL WHERE id = ?",
                (position["id"],),
            )
        updated_position = self.engine.set_position_stop(
            position["id"], 95
        )
        self.assertAlmostEqual(updated_position["stop_price"], 95)

    def test_long_stop_cannot_be_widened(self):
        position = self.authorized_open(
            self.engine, "BTCUSDT", "LONG", 1, 100, stop_price=95
        )
        with self.assertRaises(SimulationError):
            self.engine.set_position_stop(position["id"], 90)

    def test_long_stop_can_only_be_tightened(self):
        position = self.authorized_open(
            self.engine, "BTCUSDT", "LONG", 1, 100, stop_price=95
        )
        updated = self.engine.set_position_stop(position["id"], 97)
        self.assertEqual(updated["stop_price"], 97)

    def test_missing_market_price_is_reported(self):
        self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 100, stop_price=95
        )
        result = self.engine.monitor_stops({})

        self.assertEqual(result["missing_prices"], ["BTCUSDT"])
        self.assertEqual(result["closed_count"], 0)

    def test_execution_remains_disabled(self):
        self.authorized_open(self.engine, 
            "BTCUSDT", "LONG", 1, 100, stop_price=95
        )
        result = self.engine.monitor_stops({"BTCUSDT": 94})

        self.assertEqual(result["execution"], "DISABLED")

    def test_monitor_continues_after_one_close_fails(self):
        first = self.authorized_open(
            self.engine, "BTCUSDT", "LONG", 0.1, 100, stop_price=95
        )
        second = self.authorized_open(
            self.engine, "ETHUSDT", "LONG", 0.1, 100, stop_price=95
        )
        original_close = self.engine.close_position

        def fail_first(position_id, market_price):
            if position_id == first["id"]:
                raise RuntimeError("simulated close failure")
            return original_close(position_id, market_price)

        with patch.object(self.engine, "close_position", side_effect=fail_first):
            result = self.engine.monitor_stops(
                {"BTCUSDT": 94, "ETHUSDT": 94}
            )

        self.assertEqual(result["closed_count"], 1)
        self.assertEqual(result["errors"][0]["position_id"], first["id"])
        self.assertEqual(
            self.engine.get_position(second["id"])["status"], "CLOSED"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
