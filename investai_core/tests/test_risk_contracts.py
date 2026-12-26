"""Testes negativos e de imutabilidade dos contratos CORE/RISK 1.0."""

import dataclasses
import math
import unittest
from datetime import datetime, timezone

from investai_core import ContractError, RiskAssessmentRequest, RiskAssessmentResult


NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
HASH = "a" * 64


def make_request(**overrides):
    values = {
        "request_id": "req-1",
        "account_id": "account-1",
        "asset": "BTCUSDT",
        "strategy": "ma_cross",
        "timeframe": "1h",
        "action": "LONG",
        "signal_strength": 75.0,
        "reference_price": 100.0,
        "equity": 10_000.0,
        "open_positions": [
            {"asset": "ETHUSDT", "entry_price": 50.0, "quantity": 2.0,
             "attributes": {"tags": ["spot", "long"], "beta": 1.1}}
        ],
        "pending_notional": 500.0,
        "pending_risk": 10.0,
        "policy_hash": HASH,
        "snapshot_at": NOW,
    }
    values.update(overrides)
    return RiskAssessmentRequest(**values)


def make_result(**overrides):
    values = {
        "request_id": "req-1",
        "account_id": "account-1",
        "asset": "BTCUSDT",
        "strategy": "ma_cross",
        "status": "ASSESSED",
        "reason_code": "WITHIN_POLICY",
        "policy_hash": HASH,
        "assessed_at": NOW,
        "snapshot_age_seconds": 0.25,
    }
    values.update(overrides)
    return RiskAssessmentResult(**values)


class TestRiskAssessmentRequest(unittest.TestCase):
    def test_nested_snapshot_is_frozen_and_to_dict_thaws(self):
        request = make_request()
        with self.assertRaises(TypeError):
            request.open_positions[0]["asset"] = "X"
        with self.assertRaises(TypeError):
            request.open_positions[0]["attributes"]["beta"] = 2.0
        payload = request.to_dict()
        self.assertIsInstance(payload["open_positions"], list)
        self.assertIsInstance(payload["open_positions"][0], dict)
        self.assertIsInstance(payload["open_positions"][0]["attributes"]["tags"], list)
        self.assertEqual(payload["open_positions"][0]["attributes"]["beta"], 1.1)

    def test_normalizes_whitespace_and_utc_datetime(self):
        request = make_request(
            request_id=" req-2 ", account_id=" account-2 ",
            snapshot_at=datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(request.request_id, "req-2")
        self.assertEqual(request.account_id, "account-2")
        self.assertEqual(request.snapshot_at.tzinfo, timezone.utc)

    def test_invalid_identity_and_action_are_rejected(self):
        cases = [
            {"request_id": ""}, {"account_id": " "}, {"asset": "btcusdt"},
            {"strategy": ""}, {"timeframe": ""}, {"action": "BUY"},
            {"schema_version": "2.0"},
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ContractError):
                make_request(**case)

    def test_invalid_numeric_fields_are_rejected(self):
        cases = [
            {"signal_strength": True}, {"signal_strength": -0.1},
            {"signal_strength": 100.1}, {"signal_strength": math.nan},
            {"reference_price": 0.0}, {"reference_price": math.inf},
            {"equity": -1.0}, {"equity": 0.0}, {"pending_notional": 0.0},
            {"pending_notional": math.nan}, {"pending_risk": -0.1},
            {"pending_risk": True},
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ContractError):
                make_request(**case)

    def test_invalid_policy_hash_is_rejected(self):
        for value in ("short", "g" * 64, 123):
            with self.subTest(value=value), self.assertRaises(ContractError):
                make_request(policy_hash=value)

    def test_invalid_snapshot_structure_is_rejected(self):
        cases = [
            {"open_positions": "not-a-list"},
            {"open_positions": [1]},
            {"open_positions": [{1: "bad-key"}]},
            {"open_positions": [{"metric": math.inf}]},
            {"open_positions": [{"nested": object()}]},
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ContractError):
                make_request(**case)

    def test_naive_snapshot_datetime_is_rejected(self):
        with self.assertRaises(ContractError):
            make_request(snapshot_at=datetime(2026, 12, 25, 12, 0))


class TestRiskAssessmentResult(unittest.TestCase):
    def test_valid_statuses_round_trip_without_execution_authority(self):
        assessed = make_result()
        blocked = make_result(status="BLOCKED", reason_code="LIMIT", violations=("LIMIT_A",))
        not_assessed = make_result(status="NOT_ASSESSED", reason_code="STALE")
        for result in (assessed, blocked, not_assessed):
            payload = result.to_dict()
            self.assertFalse(payload["authorization_issued"])
            self.assertEqual(payload["execution"], "DISABLED")
            self.assertEqual(payload["schema_version"], "1.0")
        self.assertEqual(blocked.to_dict()["violations"], ["LIMIT_A"])

    def test_invalid_status_and_policy_hash_are_rejected(self):
        with self.assertRaises(ContractError):
            make_result(status="APPROVED")
        for value in ("bad", "z" * 64):
            with self.subTest(value=value), self.assertRaises(ContractError):
                make_result(policy_hash=value)

    def test_status_and_violations_must_agree(self):
        with self.assertRaises(ContractError):
            make_result(status="ASSESSED", violations=("X",))
        with self.assertRaises(ContractError):
            make_result(status="BLOCKED", violations=())

    def test_result_cannot_issue_or_claim_execution(self):
        with self.assertRaises(ContractError):
            make_result(authorization_issued=True)
        with self.assertRaises(ContractError):
            make_result(execution="PAPER")

    def test_invalid_result_time_age_and_schema_are_rejected(self):
        with self.assertRaises(ContractError):
            make_result(assessed_at=datetime(2026, 12, 25, 12, 0))
        for age in (-1.0, math.nan, True):
            with self.subTest(age=age), self.assertRaises(ContractError):
                make_result(snapshot_age_seconds=age)
        with self.assertRaises(ContractError):
            make_result(schema_version="2.0")


if __name__ == "__main__":
    unittest.main(verbosity=2)
