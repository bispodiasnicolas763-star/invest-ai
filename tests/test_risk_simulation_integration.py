import tempfile
import unittest
from pathlib import Path

from core.risk.manager import RiskManager
from simulation.engine import SimulationEngine


class TestRiskSimulationIntegration(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.engine = SimulationEngine(
            database_path=str(Path(self.temp.name) / "risk.db"),
            initial_balance=1000,
            account_name="risk_test",
            fee_rate=0.001,
            slippage_rate=0.0005,
            max_exposure_pct=20,
        )
        self.risk = RiskManager(
            capital=1000,
            simulation_engine=self.engine,
        )

    def tearDown(self):
        self.temp.cleanup()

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

    def test_long_accounts_for_fees_and_slippage(self):
        result = self.risk.evaluate(
            entry=100,
            stop=95,
            side="LONG",
        )

        entry_exec = 100 * 1.0005
        stop_exec = 95 * 0.9995
        loss_per_unit = (
            entry_exec - stop_exec
            + entry_exec * 0.001
            + stop_exec * 0.001
        )

        self.assertEqual(result["status"], "APROVADO_PARA_SIMULACAO")
        self.assertAlmostEqual(
            result["perda_por_unidade"], loss_per_unit, places=7
        )
        self.assertLessEqual(result["perda_potencial"], 5.0 + 1e-8)
        self.assertEqual(result["execution"], "DISABLED")

    def test_short_stop_direction_and_costs(self):
        result = self.risk.evaluate(
            entry=100,
            stop=105,
            side="SHORT",
        )

        self.assertEqual(result["status"], "APROVADO_PARA_SIMULACAO")
        self.assertGreater(
            result["preco_stop_estimado"],
            result["preco_entrada_estimado"],
        )
        self.assertLessEqual(result["perda_potencial"], 5.0 + 1e-8)

    def test_rejects_wrong_stop_direction(self):
        with self.assertRaises(ValueError):
            self.risk.evaluate(100, 105, side="LONG")

        with self.assertRaises(ValueError):
            self.risk.evaluate(100, 95, side="SHORT")

    def test_requires_side_when_integrated(self):
        with self.assertRaises(ValueError):
            self.risk.evaluate(100, 95)

    def test_existing_exposure_is_deducted(self):
        self.authorized_open(self.engine, 
            asset="EXISTING",
            side="LONG",
            quantity=1,
            market_price=150,
        )

        result = self.risk.evaluate(
            entry=100,
            stop=95,
            side="LONG",
        )

        self.assertLessEqual(
            result["exposicao"] + result["exposicao_atual"],
            200.0 + 1e-8,
        )

    def test_daily_realized_loss_blocks_new_position(self):
        position = self.authorized_open(self.engine, 
            asset="LOSS",
            side="LONG",
            quantity=1,
            market_price=100,
        )
        self.engine.close_position(
            position["id"],
            market_price=89,
        )

        result = self.risk.evaluate(
            entry=100,
            stop=95,
            side="LONG",
        )

        self.assertLess(
            result.get("pnl_realizado_diario", 0),
            0,
        )
        self.assertEqual(result["status"], "BLOQUEADO")
        self.assertEqual(result["reason"], "LIMITE_DIARIO_ATINGIDO")

    def test_capital_must_match_simulation_account(self):
        with self.assertRaises(ValueError):
            RiskManager(
                capital=500,
                simulation_engine=self.engine,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
