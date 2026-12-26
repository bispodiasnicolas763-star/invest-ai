"""Testes do investai_risk.authorization — fachada sobre o Risk Gate.

Integracao REAL com core.risk.manager + simulation.engine (duck-typed),
incluindo compatibilidade com o contrato do PR #1.
"""

import dataclasses
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.errors import ConfigError
from investai_risk.authorization import (
    AuthorizationRequest,
    RiskAuthorizationService,
)
from investai_risk.portfolio import PortfolioLimits, PortfolioRiskManager

from core.risk.manager import RiskBlockedError  # legado — gate real
from simulation.engine import (  # legado — erros do gate
    RiskAuthorizationError,
    SimulationEngine,
)


class TestAuthorizationRequest(unittest.TestCase):
    def test_valid_long(self):
        AuthorizationRequest(
            "BTCUSDT", "LONG", 100.0, 95.0, 1.0
        ).validate()

    def test_valid_short(self):
        AuthorizationRequest(
            "BTCUSDT", "SHORT", 100.0, 105.0, 1.0
        ).validate()

    def test_long_stop_above_entry_rejected(self):
        with self.assertRaises(ValueError):
            AuthorizationRequest(
                "BTCUSDT", "LONG", 100.0, 105.0, 1.0
            ).validate()

    def test_short_stop_below_entry_rejected(self):
        with self.assertRaises(ValueError):
            AuthorizationRequest(
                "BTCUSDT", "SHORT", 100.0, 95.0, 1.0
            ).validate()

    def test_invalid_side(self):
        with self.assertRaises(ValueError):
            AuthorizationRequest(
                "BTCUSDT", "FLAT", 100.0, 95.0, 1.0
            ).validate()

    def test_non_positive_values(self):
        for kwargs in (
            dict(asset="", side="LONG", entry=100.0, stop=95.0,
                 quantity=1.0),
            dict(asset="X", side="LONG", entry=0, stop=95.0,
                 quantity=1.0),
            dict(asset="X", side="LONG", entry=100.0, stop=95.0,
                 quantity=0),
            dict(asset="X", side="LONG", entry=100.0, stop=95.0,
                 quantity=1.0, ttl_seconds=0),
        ):
            with self.assertRaises(ValueError):
                AuthorizationRequest(**kwargs).validate()

    def test_non_finite_bool_and_huge_values_rejected(self):
        for field, value in (
            ("entry", True), ("stop", float("nan")),
            ("quantity", float("inf")), ("ttl_seconds", 10 ** 10_000),
        ):
            data = {"asset": "BTCUSDT", "side": "LONG", "entry": 100.0,
                    "stop": 95.0, "quantity": 1.0}
            data[field] = value
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    AuthorizationRequest(**data).validate()

    def test_ttl_above_gate_limit_rejected(self):
        with self.assertRaises(ValueError):
            AuthorizationRequest(
                "BTCUSDT", "LONG", 100.0, 95.0, 1.0,
                ttl_seconds=600.1,
            ).validate()


class TestRiskAuthorizationService(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = SimulationEngine(
            database_path=str(Path(self.tmp.name) / "sim.db"),
            initial_balance=10_000.0,
            account_name="TESTE",
        )
        self.service = RiskAuthorizationService(engine=self.engine)

    def tearDown(self):
        self.tmp.cleanup()

    def test_contract_validation_on_real_objects(self):
        # construtor ja valida; os atributos devem ser os do legado
        self.assertIs(
            self.service.risk_manager, self.engine.risk_manager
        )

    def test_missing_contract_rejected(self):
        class SemGate:
            def __init__(self):
                self.risk_manager = object()

        with self.assertRaises(ValueError) as ctx:
            RiskAuthorizationService(engine=SemGate())
        self.assertIn("issue_authorization", str(ctx.exception))

    def test_no_engine_no_manager_rejected(self):
        with self.assertRaises(ValueError):
            RiskAuthorizationService()

    def test_issue_and_verify_roundtrip(self):
        request = AuthorizationRequest(
            "BTCUSDT", "LONG", 100.0, 99.5, 1.0
        )
        authorization = self.service.issue(request)
        # contrato legado: None quando valida
        self.assertIsNone(self.service.verify(authorization))

    def test_tampered_authorization_rejected(self):
        request = AuthorizationRequest(
            "BTCUSDT", "LONG", 100.0, 99.5, 1.0
        )
        authorization = self.service.issue(request)
        forged = dataclasses.replace(
            authorization, nonce="f" * 32
        )
        with self.assertRaises(RiskBlockedError) as ctx:
            self.service.verify(forged)
        self.assertIn("ASSINATURA_INVALIDA", str(ctx.exception))

    def test_gate_rejects_quantity_above_approved(self):
        """O gate limita a quantidade; acima do aprovado = reprovado."""
        request = AuthorizationRequest(
            "BTCUSDT", "LONG", 100.0, 99.5, 1.0
        )
        authorization = self.service.issue(request)
        with self.assertRaises(RiskAuthorizationError):
            self.engine.open_position(
                "BTCUSDT", "LONG", 1000.0, 100.0, 99.5,
                authorization=authorization,
            )

    def test_pre_flight_invalid_params(self):
        request = AuthorizationRequest(
            "BTCUSDT", "LONG", 100.0, 105.0, 1.0  # stop invalido
        )
        with self.assertRaises(ValueError):
            self.service.issue(request)

    def test_simulation_only_guardrail(self):
        with patch.dict(
            os.environ, {"INVEST_AI_MODE": "REAL"}
        ):
            with self.assertRaises(ConfigError):
                self.service.assert_simulation_only()

    def test_authorize_and_open_full_flow(self):
        position_id = self.service.authorize_and_open(
            "BTCUSDT", "LONG", 1.0, 100.0, 99.5
        )
        self.assertTrue(position_id)
        positions = self.engine.list_open_positions()
        self.assertEqual(len(positions), 1)
        self.assertEqual(positions[0]["asset"], "BTCUSDT")

    def test_authorize_and_open_rejects_bad_side(self):
        with self.assertRaises(ValueError):
            self.service.authorize_and_open(
                "BTCUSDT", "CALL", 1.0, 100.0, 99.5
            )

    def test_authorize_and_open_without_engine(self):
        service = RiskAuthorizationService(
            risk_manager=self.engine.risk_manager
        )
        with self.assertRaises(ValueError):
            service.authorize_and_open(
                "BTCUSDT", "LONG", 1.0, 100.0, 99.5
            )

    def test_nonce_single_use_even_via_service(self):
        request = AuthorizationRequest(
            "BTCUSDT", "LONG", 100.0, 99.5, 1.0
        )
        authorization = self.service.issue(request)
        self.engine.open_position(
            "BTCUSDT", "LONG", 1.0, 100.0, 99.5,
            authorization=authorization,
        )
        # reutilizar a MESMA autorizacao: recusado
        with self.assertRaises(RiskAuthorizationError):
            self.engine.open_position(
                "BTCUSDT", "LONG", 1.0, 100.0, 99.5,
                authorization=authorization,
            )

    def test_evaluate_delegates(self):
        result = self.service.evaluate(
            entry=100.0, stop=99.5, side="LONG"
        )
        self.assertEqual(result["status"], "APROVADO_PARA_SIMULACAO")

    def test_portfolio_pre_flight_blocks_second_position(self):
        manager = PortfolioRiskManager(
            PortfolioLimits(
                max_open_positions=1,
                max_concentration_percent=100.0,
            )
        )
        service = RiskAuthorizationService(
            engine=self.engine, portfolio_manager=manager
        )
        service.authorize_and_open(
            "BTCUSDT", "LONG", 1.0, 100.0, 99.5
        )
        with self.assertRaises(RiskBlockedError) as ctx:
            service.authorize_and_open(
                "ETHUSDT", "LONG", 1.0, 100.0, 99.5
            )
        self.assertIn("MAX_POSICOES", str(ctx.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
