"""Contrato versionado de consulta RISK sem autoridade de execucao."""

import dataclasses
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from investai_core import ContractError, RiskAssessmentResult
from investai_risk import (
    PortfolioLimits,
    PortfolioRiskAdvisory,
    SimulationRiskRequestBuilder,
)
from simulation.engine import SimulationEngine


class _SnapshotEngine:
    def __init__(self, base_engine, base_snapshot, positions, *, equity):
        self.base_engine = base_engine
        self.base_snapshot = base_snapshot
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


class TestPortfolioRiskAdvisory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "risk-advisory.db"
        self.limits = PortfolioLimits(
            max_open_positions=5,
            max_concentration_percent=100.0,
            max_open_risk_percent=100.0,
            max_by_asset_class_percent={"CRYPTO": 40.0, "ETF": 100.0},
        )
        self.metadata = {
            "BTCUSDT": {"asset_class": "CRYPTO"},
            "ETHUSDT": {"asset_class": "CRYPTO"},
            "IVVB11": {"asset_class": "ETF"},
        }
        self.engine = SimulationEngine(
            database_path=self.db,
            initial_balance=2000.0,
            account_name="advisory",
            fee_rate=0.0,
            slippage_rate=0.0,
            max_exposure_pct=100.0,
            portfolio_limits=self.limits,
            portfolio_metadata_by_symbol=self.metadata,
        )
        # O snapshot de teste inclui uma posicao ETF sintetica. Assim, a
        # avaliacao consultiva testa concentracao sem depender dos limites de
        # autorizacao por operacao do motor legado.
        base_snapshot = self.engine.get_portfolio_risk_snapshot()
        self.snapshot_engine = _SnapshotEngine(
            self.engine,
            base_snapshot,
            [{"asset": "IVVB11", "entry_price": 100.0, "quantity": 10.0,
              "stop_price": 99.0}],
            equity=2000.0,
        )
        self.assessor = PortfolioRiskAdvisory.from_engine(self.snapshot_engine)
        self.builder = SimulationRiskRequestBuilder(
            self.snapshot_engine,
            lambda asset, strategy, signal, price, timeframe: {
                "pending_notional": 100.0,
                "pending_risk": 5.0,
            },
        )
        self.signal = {"action": "LONG", "strength": 75.0, "reason": {"test": True}}

    def tearDown(self):
        self.tmp.cleanup()

    def build_request(self, *, notional=None):
        if notional is None:
            builder = self.builder
        else:
            builder = SimulationRiskRequestBuilder(
                self.snapshot_engine,
                lambda *args: {"pending_notional": notional, "pending_risk": 5.0},
            )
        return builder.build_request(
            asset="BTCUSDT", strategy="ma_cross", signal=self.signal,
            timeframe="1h", reference_price=100.0,
        )

    def test_builder_and_assessor_return_assessed_without_authorization(self):
        request = self.build_request()
        result = self.assessor.assess(request)
        self.assertIsInstance(result, RiskAssessmentResult)
        self.assertEqual(result.status, "ASSESSED")
        self.assertEqual(result.reason_code, "WITHIN_CONFIGURED_POLICY")
        self.assertFalse(result.authorization_issued)
        self.assertEqual(result.execution, "DISABLED")
        self.assertEqual(result.policy_hash, request.policy_hash)

    def test_group_concentration_violation_returns_blocked(self):
        request = self.build_request(notional=1000.0)
        result = self.assessor.assess(request)
        self.assertEqual(result.status, "BLOCKED")
        self.assertTrue(any("CONCENTRACAO_ASSET_CLASS" in item for item in result.violations))
        self.assertFalse(result.authorization_issued)

    def test_policy_hash_mismatch_is_not_assessed(self):
        request = self.build_request()
        altered = dataclasses.replace(request, policy_hash="0" * 64)
        result = self.assessor.assess(altered)
        self.assertEqual(result.status, "NOT_ASSESSED")
        self.assertEqual(result.reason_code, "POLICY_HASH_MISMATCH")

    def test_request_from_another_account_is_not_assessed(self):
        request = self.build_request()
        foreign = dataclasses.replace(request, account_id="different-account")
        result = self.assessor.assess(foreign)
        self.assertEqual(result.status, "NOT_ASSESSED")
        self.assertEqual(result.reason_code, "ACCOUNT_CONTEXT_MISMATCH")

    def test_stale_snapshot_is_not_assessed(self):
        request = self.build_request()
        stale = dataclasses.replace(
            request, snapshot_at=datetime.now(timezone.utc) - timedelta(minutes=5)
        )
        result = self.assessor.assess(stale)
        self.assertEqual(result.status, "NOT_ASSESSED")
        self.assertEqual(result.reason_code, "STALE_SNAPSHOT")

    def test_future_snapshot_is_not_assessed(self):
        request = self.build_request()
        future = dataclasses.replace(
            request, snapshot_at=datetime.now(timezone.utc) + timedelta(minutes=2)
        )
        result = self.assessor.assess(future)
        self.assertEqual(result.status, "NOT_ASSESSED")
        self.assertEqual(result.reason_code, "SNAPSHOT_FROM_FUTURE")

    def test_advisory_constructor_rejects_invalid_policy_envelopes(self):
        valid = self.engine.get_portfolio_risk_snapshot()["portfolio_policy"]
        account = str(self.engine.account_id)
        bad_cases = [
            (None, account, 30.0),
            ({"limits": {}, "metadata": {}}, account, 30.0),
            ({**valid, "config_hash": "short"}, account, 30.0),
            ({**valid, "config_hash": "z" * 64}, account, 30.0),
            (valid, "", 30.0),
            (valid, account, 0.0),
            (valid, account, True),
            (valid, account, float("inf")),
        ]
        for policy, account_id, age in bad_cases:
            with self.subTest(policy=policy, account_id=account_id, age=age):
                with self.assertRaises((TypeError, ValueError)):
                    PortfolioRiskAdvisory(
                        policy, account_id=account_id,
                        max_snapshot_age_seconds=age,
                    )

    def test_from_engine_rejects_missing_contract_or_policy(self):
        with self.assertRaises(TypeError):
            PortfolioRiskAdvisory.from_engine(object())

        class NoPolicy:
            def get_portfolio_risk_snapshot(self):
                return {"account_id": "a", "portfolio_policy": None}

        with self.assertRaisesRegex(ValueError, "politica"):
            PortfolioRiskAdvisory.from_engine(NoPolicy())

    def test_builder_rejects_invalid_engine_and_sizer(self):
        with self.assertRaises(TypeError):
            SimulationRiskRequestBuilder(object(), lambda *args: {})
        with self.assertRaises(TypeError):
            SimulationRiskRequestBuilder(self.snapshot_engine, None)

    def test_builder_rejects_invalid_signal_snapshot_and_sizer_output(self):
        with self.assertRaisesRegex(ValueError, "signal"):
            self.builder.build_request(
                asset="BTCUSDT", strategy="s", signal=[], timeframe="1h",
                reference_price=100,
            )

        class SnapshotStub:
            def __init__(self, snapshot):
                self.snapshot = snapshot
            def get_portfolio_risk_snapshot(self):
                return dict(self.snapshot)

        base = self.snapshot_engine.get_portfolio_risk_snapshot()
        cases = [
            ({**base, "schema_version": "2.0"}, self.builder.proposal_sizer),
            ({**base, "execution": "PAPER"}, self.builder.proposal_sizer),
            ({**base, "account_id": None}, self.builder.proposal_sizer),
            ({**base, "portfolio_policy": None}, self.builder.proposal_sizer),
            (base, lambda *args: None),
            (base, lambda *args: {"pending_notional": 10}),
        ]
        for snapshot, sizer in cases:
            with self.subTest(snapshot=snapshot, sizer=sizer):
                builder = SimulationRiskRequestBuilder(SnapshotStub(snapshot), sizer)
                with self.assertRaises((TypeError, ValueError, KeyError)):
                    builder.build_request(
                        asset="BTCUSDT", strategy="s", signal=self.signal,
                        timeframe="1h", reference_price=100,
                    )

    def test_advisory_rejects_non_request_and_marks_invalid_positions_not_assessed(self):
        with self.assertRaises(TypeError):
            self.assessor.assess({"status": "ASSESSED"})
        request = self.build_request()
        malformed_position = dataclasses.replace(
            request,
            open_positions=({"asset": "IVVB11", "entry_price": "bad", "quantity": 1.0},),
        )
        result = self.assessor.assess(malformed_position)
        self.assertEqual(result.status, "NOT_ASSESSED")
        self.assertTrue(result.reason_code.startswith("INVALID_SNAPSHOT:"))

    def test_policy_snapshot_hash_tampering_is_rejected(self):
        snapshot = self.engine.get_portfolio_risk_snapshot()["portfolio_policy"]
        snapshot["metadata"] = {"BTCUSDT": {"asset_class": "ETF"}}
        with self.assertRaisesRegex(ValueError, "hash da politica"):
            PortfolioRiskAdvisory(snapshot, account_id=str(self.engine.account_id))

    def test_contract_rejects_invalid_authorization_or_status(self):
        request = self.build_request()
        with self.assertRaises(ContractError):
            RiskAssessmentResult(
                request_id=request.request_id, account_id=request.account_id,
                asset=request.asset, strategy=request.strategy, status="ASSESSED",
                reason_code="OK", policy_hash=request.policy_hash,
                assessed_at=datetime.now(timezone.utc), authorization_issued=True,
            )
        with self.assertRaises(ContractError):
            RiskAssessmentResult(
                request_id=request.request_id, account_id=request.account_id,
                asset=request.asset, strategy=request.strategy, status="BLOCKED",
                reason_code="BLOCKED", policy_hash=request.policy_hash,
                assessed_at=datetime.now(timezone.utc), violations=(),
            )

    def test_request_snapshot_is_immutable(self):
        request = self.build_request()
        with self.assertRaises(TypeError):
            request.open_positions[0]["asset"] = "ETHUSDT"


if __name__ == "__main__":
    unittest.main(verbosity=2)
