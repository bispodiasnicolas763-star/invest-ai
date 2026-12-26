"""Testes do investai_risk.exposure — relatorios de exposicao."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_risk.exposure import ExposureCalculator


class FakeEngine:
    """Duck-typed engine para testes (mesmos metodos do legado)."""

    def __init__(self, positions=None, balance=10_000.0,
                 open_risk=None, has_estimator=False):
        self._positions = positions or []
        self._balance = balance
        self._open_risk = open_risk
        self._has_estimator = has_estimator
        if has_estimator:
            self.get_open_risk_estimate = lambda: self._open_risk

    def list_open_positions(self):
        return list(self._positions)

    def get_account(self):
        return {"account_id": "FAKE", "balance": self._balance}


def pos(symbol, price, qty, stop=1.0):
    return SimpleNamespace(
        symbol=symbol, entry_price=price, quantity=qty,
        stop_price=stop,
    )


class TestExposureCalculator(unittest.TestCase):
    def test_contract_required(self):
        with self.assertRaises(ValueError):
            ExposureCalculator(object())

    def test_report_totals(self):
        engine = FakeEngine([
            pos("BTCUSDT", 100.0, 2.0),
            pos("ETHUSDT", 50.0, 1.0),
        ])
        report = ExposureCalculator(engine).report()
        self.assertEqual(report.position_count, 2)
        self.assertAlmostEqual(report.total_exposure, 250.0)
        self.assertAlmostEqual(report.largest_position, 200.0)
        self.assertEqual(report.symbols, ("BTCUSDT", "ETHUSDT"))
        # Fallback calcula distancia ate stop x quantidade (risco bruto).
        self.assertAlmostEqual(report.open_risk, 247.0)

    def test_report_empty(self):
        report = ExposureCalculator(FakeEngine()).report()
        self.assertEqual(report.position_count, 0)
        self.assertEqual(report.total_exposure, 0.0)

    def test_open_risk_from_pr1_estimator(self):
        """Compatibilidade PR #1: get_open_risk_estimate quando existe."""
        engine = FakeEngine(
            [pos("BTCUSDT", 100.0, 1.0)],
            has_estimator=True, open_risk=123.4,
        )
        report = ExposureCalculator(engine).report()
        self.assertEqual(report.open_risk, 123.4)

    def test_broken_estimator_yields_none(self):
        engine = FakeEngine([pos("BTCUSDT", 100.0, 1.0)],
                            has_estimator=True)
        engine.get_open_risk_estimate = lambda: (_ for _ in ()).throw(
            RuntimeError("quebrou")
        )
        report = ExposureCalculator(engine).report()
        self.assertAlmostEqual(report.open_risk, 99.0)

    def test_missing_stop_makes_aggregate_risk_unknown(self):
        engine = FakeEngine([pos("BTCUSDT", 100.0, 1.0, stop=None)])
        report = ExposureCalculator(engine).report()
        self.assertIsNone(report.open_risk)

    def test_concentration(self):
        engine = FakeEngine([
            pos("BTCUSDT", 100.0, 2.0),   # 200
            pos("ETHUSDT", 50.0, 1.0),    # 50
        ])
        concentration = ExposureCalculator(engine).concentration_by_symbol()
        self.assertAlmostEqual(concentration["BTCUSDT"], 0.8)
        self.assertAlmostEqual(concentration["ETHUSDT"], 0.2)

    def test_concentration_empty(self):
        self.assertEqual(
            ExposureCalculator(FakeEngine()).concentration_by_symbol(), {}
        )

    def test_unprotected_positions(self):
        engine = FakeEngine([
            pos("BTCUSDT", 100.0, 1.0, stop=None),
            pos("ETHUSDT", 50.0, 1.0, stop=45.0),
        ])
        unprotected = ExposureCalculator(engine).unprotected_positions()
        self.assertEqual([p.symbol for p in unprotected], ["BTCUSDT"])


class TestExposureWithRealEngine(unittest.TestCase):
    """Integracao com o SimulationEngine legado real."""

    def setUp(self):
        import tempfile

        from simulation.engine import SimulationEngine

        self.tmp = tempfile.TemporaryDirectory()
        self.engine = SimulationEngine(
            database_path=str(Path(self.tmp.name) / "sim.db"),
            initial_balance=10_000.0,
            account_name="TESTE",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def _authorized_open(self, asset, side, qty, price, stop):
        authorization = self.engine.risk_manager.issue_authorization(
            asset=asset, side=side, entry=price, stop=stop,
            quantity=qty,
        )
        return self.engine.open_position(
            asset, side, qty, price, stop,
            authorization=authorization,
        )

    def test_report_on_real_engine(self):
        calculator = ExposureCalculator(self.engine)
        report = calculator.report()
        self.assertEqual(report.account_id, self.engine.account_id)
        self.assertEqual(report.position_count, 0)

        result = self._authorized_open(
            "BTCUSDT", "LONG", 1.0, 100.0, 95.0
        )
        self.assertEqual(result["status"], "OPEN")
        report = calculator.report()
        self.assertEqual(report.position_count, 1)
        # entry_price do legado ja inclui slippage (100 * 1.0005)
        self.assertAlmostEqual(report.total_exposure, 100.05)
        # Fallback local: distancia real ate o stop x quantidade.
        self.assertAlmostEqual(report.open_risk, abs(100.05 - 95.0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
