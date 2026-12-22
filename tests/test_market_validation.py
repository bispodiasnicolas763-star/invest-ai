import unittest

from core.intelligence.market import MarketIntelligence


class TestMarketValidation(unittest.TestCase):

    def setUp(self):
        self.market = MarketIntelligence()
        self.valid_prices = [100.0 + i for i in range(25)]

    def test_positive_prices(self):
        result = self.market.analyze(self.valid_prices)
        self.assertGreater(result["preco"], 0)

    def test_nan_rejected(self):
        for value in [float("nan")]:
            prices = self.valid_prices.copy()
            prices[-1] = value
            with self.assertRaises(ValueError):
                self.market.analyze(prices)

    def test_infinity_rejected(self):
        for value in [float("inf"), float("-inf")]:
            prices = self.valid_prices.copy()
            prices[-1] = value
            with self.assertRaises(ValueError):
                self.market.analyze(prices)

    def test_zero_rejected(self):
        prices = self.valid_prices.copy()
        prices[-1] = 0
        with self.assertRaises(ValueError):
            self.market.analyze(prices)

    def test_negative_rejected(self):
        prices = self.valid_prices.copy()
        prices[-1] = -10
        with self.assertRaises(ValueError):
            self.market.analyze(prices)

    def test_text_rejected(self):
        prices = self.valid_prices.copy()
        prices[-1] = "100"
        with self.assertRaises(ValueError):
            self.market.analyze(prices)

    def test_boolean_rejected(self):
        prices = self.valid_prices.copy()
        prices[-1] = True
        with self.assertRaises(ValueError):
            self.market.analyze(prices)


if __name__ == "__main__":
    unittest.main(verbosity=2)
