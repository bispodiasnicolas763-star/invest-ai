import unittest

from core.risk.manager import RiskManager


class TestRiskLimits(unittest.TestCase):

    def test_invalid_risk_percentages(self):
        for value in [0, -1, 101, float("nan"), float("inf")]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    RiskManager(capital=300, trade_risk_pct=value)

    def test_invalid_daily_percentages(self):
        for value in [0, -1, 101, float("nan"), float("inf")]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    RiskManager(capital=300, daily_loss_pct=value)

    def test_invalid_exposure_percentages(self):
        for value in [0, -1, 101, float("nan"), float("inf")]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    RiskManager(capital=300, max_exposure_pct=value)

    def test_boolean_values_rejected(self):
        with self.assertRaises(ValueError):
            RiskManager(capital=True)

        manager = RiskManager(capital=300)

        with self.assertRaises(ValueError):
            manager.evaluate(entry=True, stop=95)

    def test_daily_limit_blocks_operation(self):
        manager = RiskManager(
            capital=300,
            daily_loss_pct=1.0
        )

        result = manager.evaluate(
            entry=100,
            stop=95,
            daily_loss=3.0
        )

        self.assertEqual(result["status"], "BLOQUEADO")
        self.assertEqual(
            result["reason"],
            "LIMITE_DIARIO_ATINGIDO"
        )

    def test_remaining_daily_risk(self):
        manager = RiskManager(capital=300)

        result = manager.evaluate(
            entry=100,
            stop=95,
            daily_loss=2.0
        )

        self.assertEqual(result["status"], "APROVADO_PARA_SIMULACAO")
        self.assertAlmostEqual(result["risco_efetivo"], 1.0)
        self.assertAlmostEqual(result["perda_potencial"], 1.0)

    def test_exposure_cap(self):
        manager = RiskManager(
            capital=300,
            trade_risk_pct=0.5,
            max_exposure_pct=20
        )

        result = manager.evaluate(
            entry=100,
            stop=1,
            daily_loss=0
        )

        self.assertLessEqual(result["exposicao"], 60.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
