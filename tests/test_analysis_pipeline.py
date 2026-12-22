import unittest
import math

from core.intelligence.market import MarketIntelligence
from core.intelligence.strategy import StrategyLab
from core.decision.engine import DecisionEngine


class TestAnalysisPipeline(unittest.TestCase):

    def setUp(self):
        self.prices = [
            100 + (i * 0.08) + (0.05 if i % 2 == 0 else -0.05)
            for i in range(120)
        ]

        self.market = MarketIntelligence()
        self.strategy = StrategyLab()
        self.decision = DecisionEngine(minimum_score=70)

    def test_market_analysis(self):
        result = self.market.analyze(self.prices)

        self.assertGreater(result["preco"], 0)
        self.assertTrue(0 <= result["rsi"] <= 100)
        self.assertGreaterEqual(
            result["volatilidade_percentual"], 0
        )
        self.assertIn(
            result["sinal"],
            ["POSSIVEL_ALTA", "POSSIVEL_BAIXA", "NEUTRO"]
        )

    def test_strategy_analysis(self):
        result = self.strategy.evaluate(self.prices)

        self.assertIn(
            result["regime"],
            ["ALTA", "BAIXA", "LATERAL"]
        )
        self.assertIn(
            result["sinal"],
            ["POSSIVEL_ALTA", "POSSIVEL_BAIXA", "NEUTRO"]
        )

    def test_decision_integration(self):
        market = self.market.analyze(self.prices)
        strategy = self.strategy.evaluate(self.prices)

        analysis = {
            "preco": market["preco"],
            "rsi": market["rsi"],
            "volatilidade_percentual":
                market["volatilidade_percentual"],
            "sinal": strategy["sinal"],
            "regime": strategy["regime"],
        }

        result = self.decision.evaluate("TESTUSDT", analysis)

        self.assertEqual(result["ativo"], "TESTUSDT")
        self.assertIn(result["direcao"], ["COMPRA", "VENDA", "AGUARDAR"])
        self.assertIn(result["execucao"], ["DESATIVADA", "DISABLED"])

    def test_invalid_prices(self):
        with self.assertRaises(ValueError):
            self.market.analyze([100, 101, 102])

    def test_non_finite_prices(self):
        prices = self.prices.copy()
        prices[-1] = float("nan")

        with self.assertRaises(ValueError):
            self.market.analyze(prices)


if __name__ == "__main__":
    unittest.main(verbosity=2)
