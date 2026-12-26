import unittest

from investai_quant import BlockBootstrap


class TestBlockBootstrap(unittest.TestCase):
    def setUp(self):
        self.bootstrap = BlockBootstrap()

    def test_reproducible_for_same_seed(self):
        returns = [0.01, -0.02, 0.015, -0.005, 0.007]
        a = self.bootstrap.run(returns, simulations=100, horizon=30, seed=123)
        b = self.bootstrap.run(returns, simulations=100, horizon=30, seed=123)
        self.assertEqual(a, b)

    def test_different_seed_changes_paths(self):
        returns = [0.03, -0.04, 0.01, -0.02, 0.005]
        a = self.bootstrap.run(returns, simulations=100, horizon=20, seed=1)
        b = self.bootstrap.run(returns, simulations=100, horizon=20, seed=2)
        self.assertNotEqual(a.terminal_equity, b.terminal_equity)

    def test_all_zero_returns_keep_equity_constant(self):
        report = self.bootstrap.run([0, 0, 0], simulations=10, horizon=20)
        self.assertEqual(set(report.terminal_equity), {1.0})
        self.assertEqual(report.value_at_risk_percent, 0.0)
        self.assertEqual(report.conditional_value_at_risk_percent, 0.0)
        self.assertEqual(report.max_drawdown_p95_percent, 0.0)

    def test_block_size_and_horizon_reported(self):
        report = self.bootstrap.run([0.01, -0.01], simulations=5, horizon=7, block_size=3)
        self.assertEqual(report.block_size, 3)
        self.assertEqual(report.horizon, 7)
        self.assertEqual(len(report.terminal_equity), 5)

    def test_loss_distribution_has_positive_var_and_cvar(self):
        report = self.bootstrap.run([-0.1, -0.05, 0.01], simulations=200, horizon=10, seed=7)
        self.assertGreater(report.value_at_risk_percent, 0)
        self.assertGreaterEqual(
            report.conditional_value_at_risk_percent,
            report.value_at_risk_percent - 1e-12,
        )
        self.assertGreaterEqual(report.max_drawdown_p95_percent, 0)

    def test_cvar_tail_is_not_less_than_var_for_loss_convention(self):
        report = self.bootstrap.run([-0.2, -0.1, 0.05], simulations=500, horizon=4, seed=4)
        self.assertGreaterEqual(report.conditional_value_at_risk_percent,
                                report.value_at_risk_percent - 1e-9)

    def test_positive_shocks_can_grow_equity(self):
        report = self.bootstrap.run([0.1], simulations=3, horizon=2, initial_equity=100)
        self.assertTrue(all(abs(value - 121.0) < 1e-10 for value in report.terminal_equity))

    def test_rejects_empty_and_non_sequence_data(self):
        for values in ([], "0.1", None):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.bootstrap.run(values, simulations=10)

    def test_rejects_invalid_returns(self):
        for value in (True, float("nan"), float("inf"), "0.1", -1.0, 10**10000):
            with self.subTest(value_type=type(value).__name__), self.assertRaises(ValueError):
                self.bootstrap.run([0.01, value], simulations=10)

    def test_rejects_invalid_parameters(self):
        base = dict(historical_returns=[0.01, -0.01])
        invalid = [
            {"simulations": 0}, {"simulations": True},
            {"simulations": 100001}, {"horizon": 0},
            {"horizon": True}, {"block_size": 0},
            {"block_size": False}, {"seed": True},
            {"confidence_level": 0.5}, {"confidence_level": 1.0},
            {"confidence_level": float("nan")},
            {"initial_equity": 0}, {"initial_equity": True},
            {"horizon": 100000, "simulations": 20},
        ]
        for overrides in invalid:
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                self.bootstrap.run(**(base | overrides))

    def test_rejects_equity_overflow(self):
        with self.assertRaisesRegex(ValueError, "equity simulada"):
            self.bootstrap.run([1e308], simulations=2, horizon=3)

    def test_report_is_immutable(self):
        report = self.bootstrap.run([0], simulations=2)
        with self.assertRaises(Exception):
            report.simulations = 99


if __name__ == "__main__":
    unittest.main()
