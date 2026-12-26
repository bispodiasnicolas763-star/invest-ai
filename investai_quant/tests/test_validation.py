"""Testes adversariais dos controles de inferencia exploratoria."""

import math
import unittest

from investai_quant.validation import (
    circular_block_bootstrap_mean_pvalue,
    holm_adjust,
)


class TestHolmAdjustment(unittest.TestCase):
    def test_adjustment_is_bounded_and_monotonic_in_sorted_order(self):
        values = holm_adjust({"h1": 0.01, "h2": 0.04, "h3": 0.03, "h4": 0.9})
        ordered = sorted(values.items(), key=lambda item: {"h1": 0.01, "h2": 0.04, "h3": 0.03, "h4": 0.9}[item[0]])
        adjusted = [value for _, value in ordered]
        self.assertEqual(adjusted, sorted(adjusted))
        self.assertTrue(all(0 <= value <= 1 for value in adjusted))

    def test_invalid_mappings_and_probabilities_rejected(self):
        for payload in ({}, [], None, {"": 0.1}, {"a": True}, {"a": -0.1}, {"a": 1.1}, {"a": math.nan}, {"a": "0.1"}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                holm_adjust(payload)


class TestCircularBlockBootstrap(unittest.TestCase):
    def test_deterministic_positive_series_returns_bounded_pvalue(self):
        returns = [0.2] * 20
        first = circular_block_bootstrap_mean_pvalue(
            returns, resamples=200, block_size=2, seed=123,
        )
        second = circular_block_bootstrap_mean_pvalue(
            returns, resamples=200, block_size=2, seed=123,
        )
        self.assertEqual(first, second)
        self.assertGreaterEqual(first, 0)
        self.assertLessEqual(first, 1)
        self.assertAlmostEqual(first, 1 / 201)

    def test_nonpositive_mean_returns_null_pvalue(self):
        self.assertEqual(
            circular_block_bootstrap_mean_pvalue([-0.1, 0.0, -0.2], resamples=100),
            1.0,
        )

    def test_input_limits_and_nonfinite_values_rejected(self):
        invalid_inputs = (
            ([], {}),
            ([1.0], {}),
            ([0.1, math.nan], {}),
            ([0.1, True], {}),
            ([0.1, 0.2], {"resamples": 99}),
            ([0.1, 0.2], {"block_size": 3}),
            ([0.1, 0.2], {"seed": True}),
        )
        for values, kwargs in invalid_inputs:
            with self.subTest(values=values, kwargs=kwargs), self.assertRaises(ValueError):
                circular_block_bootstrap_mean_pvalue(values, **kwargs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
