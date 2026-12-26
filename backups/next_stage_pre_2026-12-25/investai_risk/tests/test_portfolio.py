"""Testes do investai_risk.portfolio — limites de carteira."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_risk.portfolio import (
    PortfolioLimits,
    PortfolioRiskManager,
)

try:
    from core.risk.manager import RiskBlockedError
except ImportError:  # pragma: no cover
    from investai_risk.portfolio import RiskBlockedError


class FakeEngine:
    def __init__(self, positions=None, balance=10_000.0,
                 open_risk=None):
        self._positions = positions or []
        self._balance = balance
        self._open_risk = open_risk

    def list_open_positions(self):
        return list(self._positions)

    def get_account(self):
        return {"account_id": "FAKE", "balance": self._balance}

    def get_open_risk_estimate(self):
        return self._open_risk


def pos(symbol, price, qty, stop=1.0):
    return SimpleNamespace(
        symbol=symbol, entry_price=price, quantity=qty,
        stop_price=stop,
    )


class TestPortfolioLimits(unittest.TestCase):
    def test_defaults(self):
        limits = PortfolioLimits()
        self.assertEqual(limits.max_open_positions, 5)
        self.assertEqual(limits.max_concentration_percent, 40.0)

    def test_immutable_and_validated(self):
        with self.assertRaises(Exception):
            PortfolioLimits().max_open_positions = 99
        with self.assertRaises(ValueError):
            PortfolioLimits(max_open_positions=0)
        with self.assertRaises(ValueError):
            PortfolioLimits(max_concentration_percent=0)
        with self.assertRaises(ValueError):
            PortfolioLimits(max_open_risk_percent=150)


class TestPortfolioRiskManager(unittest.TestCase):
    def test_ok_when_within_limits(self):
        # 3 posicoes iguais => 33.3% cada (< 40% de concentracao)
        engine = FakeEngine([
            pos("BTCUSDT", 100.0, 1.0, stop=99.5),
            pos("ETHUSDT", 100.0, 1.0, stop=99.5),
            pos("SOLUSDT", 100.0, 1.0, stop=99.5),
        ])
        manager = PortfolioRiskManager(PortfolioLimits())
        report = manager.check(engine)
        self.assertTrue(report.ok, report.violations)
        manager.require_no_violations(engine)  # nao levanta

    def test_max_positions_violation(self):
        engine = FakeEngine([pos(f"S{i}", 100.0, 1.0)
                             for i in range(3)])
        manager = PortfolioRiskManager(
            PortfolioLimits(max_open_positions=2)
        )
        report = manager.check(engine)
        self.assertFalse(report.ok)
        self.assertTrue(
            any("MAX_POSICOES" in v for v in report.violations)
        )
        with self.assertRaises(RiskBlockedError):
            manager.require_no_violations(engine)

    def test_concentration_violation(self):
        engine = FakeEngine([
            pos("BTCUSDT", 100.0, 4.0),   # 400 de 450 = 88.9%
            pos("ETHUSDT", 50.0, 1.0),    # 50
        ])
        manager = PortfolioRiskManager(
            PortfolioLimits(max_concentration_percent=40.0)
        )
        report = manager.check(engine)
        self.assertFalse(report.ok)
        self.assertTrue(
            any("CONCENTRACAO[BTCUSDT]" in v
                for v in report.violations)
        )

    def test_open_risk_violation(self):
        engine = FakeEngine(
            [pos("BTCUSDT", 100.0, 1.0)],
            balance=10_000.0,
            open_risk=500.0,  # 5% > 2%
        )
        manager = PortfolioRiskManager(PortfolioLimits())
        report = manager.check(engine)
        self.assertFalse(report.ok)
        self.assertTrue(
            any("RISCO_ABERTO" in v for v in report.violations)
        )

    def test_open_risk_is_derived_when_engine_estimator_returns_none(self):
        engine = FakeEngine([pos("BTCUSDT", 100.0, 1.0, stop=95.0)])
        manager = PortfolioRiskManager(
            PortfolioLimits(max_concentration_percent=100.0)
        )
        report = manager.check(engine)
        self.assertTrue(report.ok, report.violations)
        self.assertAlmostEqual(report.open_risk, 5.0)

    def test_pending_risk_is_included_in_portfolio_cap(self):
        engine = FakeEngine([], balance=10_000.0)
        manager = PortfolioRiskManager(
            PortfolioLimits(max_open_risk_percent=0.05,
                            max_concentration_percent=100.0)
        )
        report = manager.check(engine, pending_risk=10.0)
        self.assertFalse(report.ok)
        self.assertAlmostEqual(report.open_risk, 10.0)
        self.assertTrue(any("RISCO_ABERTO" in item
                            for item in report.violations))

    def test_pending_values_are_validated(self):
        manager = PortfolioRiskManager()
        engine = FakeEngine()
        for kwargs in (
            {"pending_opens": True},
            {"pending_notional": float("nan")},
            {"pending_risk": float("inf")},
            {"pending_notional": 10.0},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    manager.check(engine, **kwargs)

    def test_unprotected_position_blocks(self):
        engine = FakeEngine([pos("BTCUSDT", 100.0, 1.0, stop=None)])
        manager = PortfolioRiskManager(PortfolioLimits())
        report = manager.check(engine)
        self.assertFalse(report.ok)
        self.assertTrue(
            any("POSICAO_SEM_STOP" in v for v in report.violations)
        )


class TestPortfolioWithRealEngine(unittest.TestCase):
    def setUp(self):
        from simulation.engine import SimulationEngine

        self.tmp = tempfile.TemporaryDirectory()
        self.engine = SimulationEngine(
            database_path=str(Path(self.tmp.name) / "sim.db"),
            initial_balance=10_000.0,
            account_name="TESTE",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def _open(self, asset, price=100.0, stop=99.5):
        authorization = self.engine.risk_manager.issue_authorization(
            asset=asset, side="LONG", entry=price, stop=stop,
            quantity=1.0,
        )
        return self.engine.open_position(
            asset, "LONG", 1.0, price, stop,
            authorization=authorization,
        )

    def test_real_engine_within_limits(self):
        # posicao unica = 100% de concentracao: limite explicito
        manager = PortfolioRiskManager(
            PortfolioLimits(max_concentration_percent=100.0)
        )
        report = manager.check(self.engine)
        self.assertTrue(report.ok, report.violations)
        self.assertEqual(report.position_count, 0)

        self._open("BTCUSDT")
        report = manager.check(self.engine)
        self.assertTrue(report.ok, report.violations)
        self.assertEqual(report.position_count, 1)

    def test_real_engine_max_positions(self):
        manager = PortfolioRiskManager(
            PortfolioLimits(
                max_open_positions=1,
                max_concentration_percent=100.0,
            )
        )
        self._open("BTCUSDT")
        self._open("ETHUSDT")
        report = manager.check(self.engine)
        self.assertFalse(report.ok)
        self.assertTrue(
            any("MAX_POSICOES" in v for v in report.violations)
        )
        with self.assertRaises(RiskBlockedError):
            manager.require_no_violations(self.engine)


if __name__ == "__main__":
    unittest.main(verbosity=2)
