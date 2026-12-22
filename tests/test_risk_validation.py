import unittest

from core.risk.manager import RiskManager


class TestRiskValidation(unittest.TestCase):

    def setUp(self):
        self.manager = RiskManager(capital=300)

    def test_valid_calculation(self):
        result = self.manager.evaluate(
            entry=100,
            stop=95,
            daily_loss=0
        )
        self.assertEqual(
            result["status"],
            "APROVADO_PARA_SIMULACAO"
        )

    def test_invalid_capital(self):
        for value in [float("nan"), float("inf"), float("-inf")]:
            with self.subTest(capital=value):
                with self.assertRaises(ValueError):
                    RiskManager(capital=value)

    def test_invalid_entry(self):
        for value in [float("nan"), float("inf"), float("-inf")]:
            with self.subTest(entry=value):
                with self.assertRaises(ValueError):
                    self.manager.evaluate(value, 95, 0)

    def test_invalid_stop(self):
        for value in [float("nan"), float("inf"), float("-inf")]:
            with self.subTest(stop=value):
                with self.assertRaises(ValueError):
                    self.manager.evaluate(100, value, 0)

    def test_invalid_daily_loss(self):
        for value in [
            float("nan"),
            float("inf"),
            float("-inf"),
            -1
        ]:
            with self.subTest(daily_loss=value):
                with self.assertRaises(ValueError):
                    self.manager.evaluate(100, 95, value)


if __name__ == "__main__":
    unittest.main(verbosity=2)
