"""Integracao ORCHESTRATOR/RISK apenas consultiva e com contrato tipado."""

import tempfile
import unittest
from pathlib import Path

from investai_data import DataService, default_registry
from investai_orchestrator import AnalysisOrchestrator
from investai_quant import Signal, Strategy
from investai_risk import (
    PortfolioLimits,
    PortfolioRiskAdvisory,
    SimulationRiskRequestBuilder,
)
from simulation.engine import SimulationEngine


class FixedLongStrategy(Strategy):
    name = "fixed_long"
    min_bars = 2

    def evaluate(self, bars, index=None):
        return Signal("LONG", 80.0, {"source": "test_fixture"})


class FixedFlatStrategy(Strategy):
    name = "fixed_flat"
    min_bars = 2

    def evaluate(self, bars, index=None):
        return Signal("FLAT", 0.0, {"source": "test_fixture"})


class _SnapshotEngine:
    def __init__(self, base_engine, positions, *, equity):
        self.base_engine = base_engine
        self.base_snapshot = base_engine.get_portfolio_risk_snapshot()
        self.positions = positions
        self.equity = equity

    def get_portfolio_risk_snapshot(self):
        snapshot = dict(self.base_snapshot)
        snapshot["open_positions"] = [dict(item) for item in self.positions]
        snapshot["open_exposure"] = sum(
            item["entry_price"] * item["quantity"] for item in self.positions
        )
        snapshot["cash_balance"] = self.equity - snapshot["open_exposure"]
        snapshot["equity"] = self.equity
        return snapshot


class TestOrchestratorRiskContract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = SimulationEngine(
            database_path=Path(self.tmp.name) / "orchestrator-risk.db",
            initial_balance=10_000,
            account_name="orchestrator-risk",
            fee_rate=0,
            slippage_rate=0,
            max_exposure_pct=100,
            portfolio_limits=PortfolioLimits(
                max_open_positions=5,
                max_concentration_percent=100,
                max_open_risk_percent=100,
                max_by_asset_class_percent={"CRYPTO": 25, "ETF": 100},
            ),
            portfolio_metadata_by_symbol={
                "BTCUSDT": {"asset_class": "CRYPTO"},
                "IVVB11": {"asset_class": "ETF"},
            },
        )
        # Posicao ETF sintetica no snapshot: o teste exercita o contrato
        # ORCHESTRATOR/RISK, nao a autorizacao de abertura do motor legado.
        self.snapshot_engine = _SnapshotEngine(
            self.engine,
            [{"asset": "IVVB11", "entry_price": 100.0, "quantity": 50.0,
              "stop_price": 99.0}],
            equity=10_000.0,
        )
        self.request_builder = SimulationRiskRequestBuilder(
            self.snapshot_engine,
            lambda asset, strategy, signal, price, timeframe: {
                "pending_notional": 500,
                "pending_risk": 5,
            },
        )
        self.assessor = PortfolioRiskAdvisory.from_engine(self.snapshot_engine)

    def tearDown(self):
        self.tmp.cleanup()

    def make_orchestrator(self, *, strategy=None, provider=None, assessor=None):
        return AnalysisOrchestrator(
            DataService(default_registry()),
            [strategy or FixedLongStrategy()],
            minimum_bars=2,
            risk_request_provider=provider,
            risk_assessor=assessor,
        )

    def run_one(self, orchestrator):
        return orchestrator.run(
            ["BTCUSDT"], source="synthetic", timeframe="1h", limit=60
        )

    def test_within_policy_is_assessed_but_never_authorized(self):
        orchestrator = self.make_orchestrator(
            provider=self.request_builder, assessor=self.assessor
        )
        report = self.run_one(orchestrator).to_dict()
        asset = report["assets"][0]
        # 500 / 10,000 = 5%, below 25% CRYPTO policy limit.
        self.assertEqual(asset["risk_status"], "ASSESSED")
        self.assertEqual(asset["risk_assessments"][0]["status"], "ASSESSED")
        self.assertEqual(report["risk_assessment"], "ADVISORY_ONLY_NOT_AUTHORIZATION")
        self.assertFalse(report["risk_authorization_issued"])
        self.assertFalse(report["financial_orders_sent"])
        self.assertEqual(report["execution"], "DISABLED")

    def test_policy_violation_is_reported_as_blocked(self):
        large_builder = SimulationRiskRequestBuilder(
            self.snapshot_engine,
            lambda *args: {"pending_notional": 3_000, "pending_risk": 5},
        )
        report = self.run_one(self.make_orchestrator(
            provider=large_builder, assessor=self.assessor
        )).to_dict()
        asset = report["assets"][0]
        self.assertEqual(asset["risk_status"], "BLOCKED")
        self.assertEqual(asset["risk_assessments"][0]["status"], "BLOCKED")
        self.assertTrue(asset["risk_assessments"][0]["violations"])
        self.assertFalse(asset["risk_assessments"][0]["authorization_issued"])

    def test_without_adapters_remains_not_assessed(self):
        report = self.run_one(self.make_orchestrator()).to_dict()
        asset = report["assets"][0]
        self.assertEqual(asset["risk_status"], "NOT_ASSESSED")
        self.assertEqual(
            asset["risk_assessments"][0]["reason_code"],
            "RISK_ADVISORY_NOT_CONFIGURED",
        )
        self.assertEqual(
            report["risk_assessment"],
            "NOT_PERFORMED_BY_ANALYTIC_ORCHESTRATOR",
        )

    def test_flat_signal_does_not_request_portfolio_risk(self):
        report = self.run_one(self.make_orchestrator(
            strategy=FixedFlatStrategy(),
            provider=self.request_builder,
            assessor=self.assessor,
        )).to_dict()
        item = report["assets"][0]["risk_assessments"][0]
        self.assertEqual(item["status"], "NOT_ASSESSED")
        self.assertEqual(item["reason_code"], "NO_DIRECTIONAL_SIGNAL")
        self.assertFalse(item["applicable"])

    def test_adapter_exception_degrades_to_not_assessed(self):
        class FailingAssessor:
            def assess(self, request):
                raise RuntimeError("risk service unavailable")
        item = self.run_one(self.make_orchestrator(
            provider=self.request_builder, assessor=FailingAssessor()
        )).to_dict()["assets"][0]["risk_assessments"][0]
        self.assertEqual(item["status"], "NOT_ASSESSED")
        self.assertEqual(item["reason_code"], "RISK_ASSESSOR_FAILED")
        self.assertIn("risk service unavailable", item["message"])

    def test_invalid_assessor_result_contract_is_rejected(self):
        class InvalidAssessor:
            def assess(self, request):
                return {"status": "ASSESSED", "authorization_issued": False}
        item = self.run_one(self.make_orchestrator(
            provider=self.request_builder, assessor=InvalidAssessor()
        )).to_dict()["assets"][0]["risk_assessments"][0]
        self.assertEqual(item["status"], "NOT_ASSESSED")
        self.assertEqual(item["reason_code"], "INVALID_RISK_RESULT_CONTRACT")

    def test_mismatched_request_context_is_not_assessed(self):
        class MismatchedProvider:
            def build_request(self, **kwargs):
                request = self_request_builder.build_request(**kwargs)
                from dataclasses import replace
                return replace(request, strategy="different_strategy")
        self_request_builder = self.request_builder
        item = self.run_one(self.make_orchestrator(
            provider=MismatchedProvider(), assessor=self.assessor
        )).to_dict()["assets"][0]["risk_assessments"][0]
        self.assertEqual(item["status"], "NOT_ASSESSED")
        self.assertEqual(item["reason_code"], "RISK_REQUEST_CONTEXT_MISMATCH")

    def test_provider_cannot_change_reference_price_or_signal_strength(self):
        class AlteredProvider:
            def build_request(self, **kwargs):
                from dataclasses import replace
                request = self_request_builder.build_request(**kwargs)
                return replace(request, reference_price=request.reference_price + 1.0)
        self_request_builder = self.request_builder
        item = self.run_one(self.make_orchestrator(
            provider=AlteredProvider(), assessor=self.assessor
        )).to_dict()["assets"][0]["risk_assessments"][0]
        self.assertEqual(item["status"], "NOT_ASSESSED")
        self.assertEqual(item["reason_code"], "RISK_REQUEST_CONTEXT_MISMATCH")

    def test_provider_and_assessor_must_be_configured_together(self):
        with self.assertRaises(ValueError):
            self.make_orchestrator(provider=self.request_builder, assessor=None)
        with self.assertRaises(ValueError):
            self.make_orchestrator(provider=None, assessor=self.assessor)


if __name__ == "__main__":
    unittest.main(verbosity=2)
