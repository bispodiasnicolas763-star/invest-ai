import dataclasses
import tempfile
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

from core.orchestrator import CentralOrchestrator
from core.risk.manager import RiskAuthorization, RiskBlockedError
from simulation.engine import (
    RiskAuthorizationError,
    SimulationEngine,
    SimulationError,
)


class RiskGateTestCase(unittest.TestCase):
    """Cenarios obrigatorios do RISK GATE na fronteira de abertura."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp.name) / "risk_gate.db")
        self.engine = self.make_engine(
            account_name="gate_test",
            initial_balance=1000.0,
        )

    def tearDown(self):
        self.temp.cleanup()

    def make_engine(self, account_name, initial_balance, **kwargs):
        params = dict(
            database_path=self.db_path,
            initial_balance=initial_balance,
            account_name=account_name,
            fee_rate=0.001,
            slippage_rate=0.0005,
            max_exposure_pct=100.0,
        )
        params.update(kwargs)
        return SimulationEngine(**params)

    def issue(self, engine=None, asset="BTCUSDT", side="LONG",
              entry=100.0, stop=99.0, quantity=1.0, ttl_seconds=60.0):
        engine = engine or self.engine
        return engine.risk_manager.issue_authorization(
            asset=asset,
            side=side,
            entry=entry,
            stop=stop,
            quantity=quantity,
            ttl_seconds=ttl_seconds,
        )

    def open(self, engine=None, asset="BTCUSDT", side="LONG",
             quantity=1.0, market_price=100.0, stop_price=99.0,
             authorization=None):
        engine = engine or self.engine
        return engine.open_position(
            asset,
            side,
            quantity,
            market_price,
            stop_price=stop_price,
            authorization=authorization,
        )

    def counts(self, engine=None):
        engine = engine or self.engine
        with engine._connect() as db:
            positions = db.execute(
                "SELECT COUNT(*) FROM sim_positions"
            ).fetchone()[0]
            events = db.execute(
                "SELECT COUNT(*) FROM sim_events"
            ).fetchone()[0]
            usage = db.execute(
                "SELECT COUNT(*) FROM sim_authorization_usage"
            ).fetchone()[0]
        cash = engine.get_account()["cash_balance"]
        return positions, events, usage, cash


class TestRiskGate(RiskGateTestCase):

    # --- requisito 1 e 2: sem aprovacao efetiva, sem abertura ---

    def test_open_without_authorization_is_rejected(self):
        before = self.counts()
        with self.assertRaises(RiskAuthorizationError):
            self.open(authorization=None)
        self.assertEqual(self.counts(), before)

    def test_open_without_risk_manager_fails_closed(self):
        self.engine._risk_manager = None
        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(authorization=None)
        self.assertIn("RiskManager nao configurado", str(ctx.exception))
        self.assertEqual(self.counts(), (0, 0, 0, 1000.0))

    def test_risk_authorization_error_is_simulation_error(self):
        self.assertTrue(
            issubclass(RiskAuthorizationError, SimulationError)
        )

    # --- requisito 3: nada de dicts fabricados ---

    def test_plain_dict_authorization_is_rejected(self):
        forged = {"approved": True, "quantity": 10.0}
        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(authorization=forged)
        self.assertIn("tipo nao reconhecido", str(ctx.exception))
        self.assertEqual(self.counts(), (0, 0, 0, 1000.0))

    def test_tampered_authorization_is_rejected(self):
        auth = self.issue()
        forged = dataclasses.replace(auth, quantity_approved=999.0)
        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(quantity=999.0, authorization=forged)
        self.assertIn("ASSINATURA_INVALIDA", str(ctx.exception))
        self.assertEqual(self.counts(), (0, 0, 0, 1000.0))

    # --- requisito 4: correspondencia exata com a operacao ---

    def test_quantity_above_authorized_is_rejected(self):
        auth = self.issue(quantity=1.0)
        before = self.counts()
        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(quantity=2.0, authorization=auth)
        self.assertIn(
            "Quantidade excede a quantidade aprovada",
            str(ctx.exception),
        )
        self.assertEqual(self.counts(), before)

    def test_asset_mismatch_is_rejected(self):
        auth = self.issue(asset="BTCUSDT")
        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(asset="ETHUSDT", authorization=auth)
        self.assertIn("nao corresponde ao ativo", str(ctx.exception))
        self.assertEqual(self.counts(), (0, 0, 0, 1000.0))

    def test_side_mismatch_is_rejected(self):
        auth = self.issue(side="LONG", stop=99.0)
        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(
                side="SHORT", stop_price=101.0, authorization=auth
            )
        self.assertIn("nao corresponde ao lado", str(ctx.exception))
        self.assertEqual(self.counts(), (0, 0, 0, 1000.0))

    def test_price_outside_tolerance_is_rejected(self):
        auth = self.issue(entry=100.0)
        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(market_price=105.0, authorization=auth)
        self.assertIn("Preco fora da tolerancia", str(ctx.exception))
        self.assertEqual(self.counts(), (0, 0, 0, 1000.0))

    def test_price_inside_tolerance_is_accepted(self):
        auth = self.issue(entry=100.0, quantity=1.0)
        position = self.open(
            market_price=100.5, authorization=auth
        )
        self.assertEqual(position["status"], "OPEN")
        self.assertEqual(self.counts()[:3], (1, 1, 1))

    def test_stop_mismatch_is_rejected(self):
        auth = self.issue(stop=99.0)
        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(stop_price=95.0, authorization=auth)
        self.assertIn("nao corresponde ao stop", str(ctx.exception))
        self.assertEqual(self.counts(), (0, 0, 0, 1000.0))

    def test_missing_stop_is_rejected(self):
        auth = self.issue(stop=99.0)
        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(stop_price=None, authorization=auth)
        self.assertIn("Stop valido e obrigatorio", str(ctx.exception))
        self.assertEqual(self.counts(), (0, 0, 0, 1000.0))

    def test_issuance_rejects_invalid_stop(self):
        with self.assertRaises(ValueError):
            self.issue(side="LONG", stop=101.0)

    # --- requisito 6: sem reutilizacao / sem autorizacao velha ---

    def test_authorization_cannot_be_reused(self):
        auth = self.issue()
        position = self.open(authorization=auth)
        self.assertEqual(position["status"], "OPEN")

        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(authorization=auth)
        self.assertIn("ja utilizada", str(ctx.exception))
        self.assertEqual(self.counts()[:3], (1, 1, 1))

    def test_expired_authorization_is_rejected(self):
        auth = self.issue(ttl_seconds=0.0)
        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(authorization=auth)
        self.assertIn("AUTORIZACAO_EXPIRADA", str(ctx.exception))
        self.assertEqual(self.counts(), (0, 0, 0, 1000.0))

    # --- requisito 10: isolamento entre contas ---

    def test_authorization_from_other_account_is_rejected(self):
        other = self.make_engine(
            account_name="other_gate", initial_balance=1000.0
        )
        auth = self.issue()
        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(engine=other, authorization=auth)
        self.assertIn("outra conta", str(ctx.exception))
        self.assertEqual(self.counts(other), (0, 0, 0, 1000.0))

    # --- requisito 5: revalidacao no momento da abertura ---

    def test_exposure_change_before_open_is_rejected(self):
        stale = self.issue(quantity=1.0)
        first = self.issue(quantity=1.0)

        self.open(authorization=first)

        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(authorization=stale)
        self.assertIn("revalidacao", str(ctx.exception))
        self.assertEqual(self.counts()[:3], (1, 1, 1))

    def test_daily_loss_change_before_open_is_rejected(self):
        stale = self.issue(quantity=1.0, stop=99.0)
        first = self.issue(quantity=1.0, stop=99.0)

        position = self.open(authorization=first, stop_price=99.0)
        self.engine.close_position(position["id"], market_price=89.0)

        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(authorization=stale, stop_price=99.0)
        self.assertIn("LIMITE_DIARIO_ATINGIDO", str(ctx.exception))

    # --- requisito 5: bloqueios do proprio risco ---

    def test_daily_loss_blocks_issuance(self):
        auth = self.issue(quantity=1.0, stop=99.0)
        position = self.open(authorization=auth, stop_price=99.0)
        self.engine.close_position(position["id"], market_price=89.0)

        with self.assertRaises(RiskBlockedError) as ctx:
            self.issue()
        self.assertEqual(str(ctx.exception), "LIMITE_DIARIO_ATINGIDO")

    def test_exposure_limit_blocks_issuance(self):
        auth = self.issue(quantity=None)
        self.open(
            quantity=auth.quantity_approved, authorization=auth
        )

        with self.assertRaises(RiskBlockedError) as ctx:
            self.issue()
        self.assertEqual(
            str(ctx.exception), "LIMITE_DE_EXPOSICAO_ATINGIDO"
        )

    # --- requisito 8: custos consistentes entre risco e execucao ---

    def test_costs_are_consistent_between_risk_and_execution(self):
        auth = self.issue(entry=100.0, stop=99.0, quantity=1.0)

        self.assertEqual(auth.fee_rate, self.engine.fee_rate)
        self.assertEqual(auth.slippage_rate, self.engine.slippage_rate)

        assessment = self.engine.risk_manager.evaluate(
            entry=100.0, stop=99.0, side="LONG"
        )
        expected_loss = (
            100.0 * 1.0005 - 99.0 * 0.9995
            + 100.0 * 1.0005 * 0.001
            + 99.0 * 0.9995 * 0.001
        )
        self.assertAlmostEqual(
            assessment["perda_por_unidade"], expected_loss, places=9
        )

        position = self.open(authorization=auth)
        self.assertAlmostEqual(position["entry_price"], 100.0 * 1.0005)
        self.assertAlmostEqual(
            position["entry_fee"],
            position["entry_notional"] * self.engine.fee_rate,
        )

    def test_stale_fee_configuration_is_rejected(self):
        auth = self.issue()
        self.engine.fee_rate = 0.002

        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(authorization=auth)
        self.assertIn(
            "mudaram desde a emissao", str(ctx.exception)
        )
        self.assertEqual(self.counts(), (0, 0, 0, 1000.0))

    def test_stale_risk_parameters_are_rejected(self):
        auth = self.issue()
        self.engine.risk_manager.trade_risk_pct = 1.0

        with self.assertRaises(RiskAuthorizationError) as ctx:
            self.open(authorization=auth)
        self.assertIn(
            "mudaram desde a emissao", str(ctx.exception)
        )
        self.assertEqual(self.counts(), (0, 0, 0, 1000.0))

    # --- requisito 11: falha de validacao sem gravacao parcial ---

    def test_failed_validation_leaves_no_partial_state(self):
        auth = self.issue(quantity=1.0)
        before = self.counts()

        with self.assertRaises(RiskAuthorizationError):
            self.open(quantity=2.0, authorization=auth)

        self.assertEqual(self.counts(), before)

        # a autorizacao nao foi consumida pela tentativa falha
        position = self.open(quantity=1.0, authorization=auth)
        self.assertEqual(position["status"], "OPEN")
        positions, events, usage, cash = self.counts()
        self.assertEqual((positions, events, usage), (1, 1, 1))
        self.assertLess(cash, 1000.0)

    # --- integração: orquestrador real + motor real ---

    def test_orchestrator_opens_exclusively_through_gate(self):
        orchestrator = CentralOrchestrator(
            assets=["BTCUSDT"],
            simulation_engine=self.engine,
            auto_simulate=True,
        )
        orchestrator.register_decision = (
            lambda asset, decision, analysis: 1
        )
        orchestrator.market_analyzer.analyze = lambda prices: {
            "preco": 100.0,
            "rsi": 50.0,
            "volatilidade_percentual": 1.0,
        }
        orchestrator.strategy_lab.evaluate = lambda prices: {
            "sinal": "POSSIVEL_ALTA",
            "regime": "ALTA",
        }

        candles = [
            {"open": 100.0, "high": 102.0, "low": 98.0, "close": 100.0}
            for _ in range(20)
        ]

        with patch(
            "core.orchestrator.engine.fetch_candles",
            return_value=[{}],
        ), patch(
            "core.orchestrator.engine.save_candles",
            return_value=1,
        ), patch.object(
            orchestrator,
            "get_closed_prices",
            return_value=([100.0] * 25, 123456, 1.0),
        ), patch.object(
            orchestrator,
            "get_closed_candles",
            return_value=(candles, 123456, 1.0),
        ), patch(
            "core.orchestrator.engine.AverageTrueRange.calculate",
            return_value=2.0,
        ):
            result = orchestrator.analyze_asset("BTCUSDT")

        self.assertEqual(
            result["simulation_status"], "POSICAO_SIMULADA_ABERTA"
        )
        self.assertTrue(result["elegivel_para_simulacao"])
        self.assertEqual(result["execution"], "DISABLED")

        positions = self.engine.list_open_positions()
        self.assertEqual(len(positions), 1)
        self.assertEqual(positions[0]["side"], "LONG")

        positions, events, usage, _ = self.counts()
        self.assertEqual((positions, events, usage), (1, 1, 1))

        # mesmo apos o fluxo legitimo, chamada direta segue bloqueada
        with self.assertRaises(RiskAuthorizationError):
            self.engine.open_position(
                "BTCUSDT", "LONG", 1, 100, stop_price=95
            )

    def test_revalidation_happens_after_immediate_transaction_lock(self):
        auth = self.issue(quantity=0.1)
        original = self.engine._authorize_open
        observed = {"locked": False}

        def assert_lock_then_authorize(**kwargs):
            probe = sqlite3.connect(self.db_path, timeout=0.05)
            try:
                with self.assertRaises(sqlite3.OperationalError):
                    probe.execute("BEGIN IMMEDIATE")
                observed["locked"] = True
            finally:
                probe.close()
            return original(**kwargs)

        with patch.object(
            self.engine, "_authorize_open",
            side_effect=assert_lock_then_authorize,
        ):
            self.open(quantity=0.1, authorization=auth)

        self.assertTrue(observed["locked"])

    def test_open_risk_is_reserved_against_daily_loss_limit(self):
        auth = self.issue(quantity=1.0, entry=100.0, stop=99.0)
        self.open(quantity=1.0, authorization=auth)
        risk = self.engine.get_open_risk_estimate()
        assessment = self.engine.risk_manager.evaluate(
            entry=100.0, stop=99.0, side="LONG"
        )
        self.assertGreater(risk, 0)
        self.assertLess(
            assessment["risco_efetivo"],
            self.engine.initial_balance
            * self.engine.risk_manager.daily_loss_pct / 100,
        )

    def test_unprotected_open_position_blocks_new_risk(self):
        auth = self.issue(quantity=0.1)
        position = self.open(quantity=0.1, authorization=auth)
        with self.engine._connect() as db:
            db.execute(
                "UPDATE sim_positions SET stop_price = NULL WHERE id = ?",
                (position["id"],),
            )
        assessment = self.engine.risk_manager.evaluate(
            entry=100.0, stop=99.0, side="LONG"
        )
        self.assertEqual(assessment["status"], "BLOQUEADO")
        self.assertEqual(assessment["reason"], "LIMITE_DIARIO_ATINGIDO")


if __name__ == "__main__":
    unittest.main()
