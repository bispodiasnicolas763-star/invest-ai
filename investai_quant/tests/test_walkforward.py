"""Testes do investai_quant — walk-forward e anti-leakage."""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.contracts import Bar
from investai_quant.strategies import MovingAverageCross
from investai_quant.walkforward import (
    WFConfig,
    WalkForwardReport,
    Window,
    detect_overfitting,
    generate_windows,
    run_walkforward,
)

UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)


def make_series(n):
    """Random walk deterministico (sem biblioteca externa)."""
    bars = []
    price = 100.0
    for i in range(n):
        step = ((i * 37) % 11 - 5) * 0.5  # oscilacao deterministica
        open_ = price
        close = price + step
        high = max(open_, close) + 0.5
        low = min(open_, close) - 0.5
        bars.append(
            Bar(
                symbol="BTCUSDT",
                timeframe="1h",
                open_time=START + timedelta(hours=i),
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=10.0,
            )
        )
        price = close
    return bars


class TestGenerateWindows(unittest.TestCase):
    def test_sizes_and_contiguity(self):
        config = WFConfig(train_bars=30, test_bars=10, step_bars=10)
        specs = generate_windows(100, config)
        self.assertEqual(len(specs), 7)  # treinos em 0,10,...,60
        for spec in specs:
            self.assertEqual(
                spec["train_end"], spec["test_start"]
            )  # teste comeca onde o treino termina
            self.assertEqual(
                spec["test_end"] - spec["test_start"], 10
            )
            self.assertLessEqual(spec["test_end"], 100)
            self.assertLess(
                spec["train_start"], spec["train_end"]
            )

    def test_no_test_before_train(self):
        config = WFConfig(train_bars=20, test_bars=5)
        for spec in generate_windows(60, config):
            # treino inteiramente ANTERIOR ao teste (anti-leakage)
            self.assertLessEqual(spec["train_end"], spec["test_start"])
            self.assertLess(spec["train_end"], spec["test_end"])

    def test_step_bigger_than_test_rejected(self):
        with self.assertRaises(ValueError):
            WFConfig(train_bars=10, test_bars=5, step_bars=6)

    def test_step_smaller_than_test_rejected(self):
        with self.assertRaises(ValueError):
            WFConfig(train_bars=10, test_bars=5, step_bars=4)

    def test_boolean_dimensions_rejected(self):
        with self.assertRaises(ValueError):
            WFConfig(train_bars=True, test_bars=5)

    def test_purge_and_embargo_create_explicit_gaps(self):
        config = WFConfig(train_bars=20, test_bars=5, purge_bars=2, embargo_bars=3)
        specs = generate_windows(80, config)
        first = specs[0]
        self.assertEqual(first["train_end"], 18)
        self.assertEqual(first["purge_start"], 18)
        self.assertEqual(first["purge_end"], 20)
        self.assertEqual(first["test_start"], 23)
        self.assertEqual(first["embargo_bars"], 3)
        self.assertEqual(first["purged_bars"], 2)

    def test_purge_must_leave_minimum_training_window(self):
        with self.assertRaises(ValueError):
            WFConfig(train_bars=10, test_bars=5, purge_bars=9)
        with self.assertRaises(ValueError):
            WFConfig(train_bars=10, test_bars=5, embargo_bars=-1)

    def test_insufficient_series(self):
        config = WFConfig(train_bars=50, test_bars=20)
        with self.assertRaises(ValueError):
            generate_windows(30, config)

    def test_invalid_dimensions(self):
        with self.assertRaises(ValueError):
            WFConfig(train_bars=1, test_bars=10)
        with self.assertRaises(ValueError):
            WFConfig(train_bars=10, test_bars=0)


class TestRunWalkForward(unittest.TestCase):
    def setUp(self):
        self.bars = make_series(60)
        self.config = WFConfig(train_bars=30, test_bars=10,
                               step_bars=10)
        self.strategy = MovingAverageCross(fast=3, slow=6)

    def test_run_produces_windows(self):
        report = run_walkforward(
            self.strategy, self.bars, self.config,
            symbol="BTCUSDT", timeframe="1h",
        )
        self.assertEqual(report.window_count, 3)
        self.assertTrue(report.all_contiguous)
        self.assertEqual(len(report.config_hash), 64)
        for window in report.windows:
            self.assertIn("total_return_percent",
                          window.train_metrics)
            self.assertIn("total_return_percent",
                          window.test_metrics)
            # hash por janela distinto
            self.assertEqual(len(window.config_hash), 64)

    def test_warnings_are_a_list(self):
        report = run_walkforward(
            self.strategy, self.bars, self.config
        )
        self.assertIsInstance(report.warnings, list)

    def test_report_serializable(self):
        import json

        report = run_walkforward(
            self.strategy, self.bars, self.config
        )
        payload = json.dumps(report.to_dict(), default=str)
        self.assertIn("windows", payload)

    def test_train_and_test_slices_do_not_overlap(self):
        report = run_walkforward(
            self.strategy, self.bars, self.config
        )
        for window in report.windows:
            train_range = range(window.train_start, window.train_end)
            test_range = range(window.test_start, window.test_end)
            self.assertEqual(
                set(train_range) & set(test_range), set()
            )


class TestDetectOverfitting(unittest.TestCase):
    def _report(self, train_returns, test_returns):
        windows = [
            Window(
                index=i,
                train_start=i * 10,
                train_end=i * 10 + 5,
                test_start=i * 10 + 5,
                test_end=i * 10 + 10,
                train_metrics={"total_return_percent": tr},
                test_metrics={"total_return_percent": te},
                config_hash="x",
            )
            for i, (tr, te) in enumerate(
                zip(train_returns, test_returns)
            )
        ]
        return WalkForwardReport(
            strategy="s", symbol="X", timeframe="1h",
            windows=windows,
        )

    def test_healthy_report_has_no_warnings(self):
        report = self._report([10, 12, 8], [9, 11, 7])
        self.assertEqual(detect_overfitting(report), [])

    def test_w1_positive_train_negative_test(self):
        report = self._report([10, 10], [-5, -5])
        warnings = detect_overfitting(report)
        self.assertTrue(any(w.startswith("W1") for w in warnings))

    def test_w2_degradation_over_50_percent(self):
        report = self._report([10, 10], [4, 4])
        warnings = detect_overfitting(report)
        self.assertTrue(any(w.startswith("W2") for w in warnings))
        self.assertFalse(any(w.startswith("W1") for w in warnings))

    def test_w3_minority_positive_windows(self):
        report = self._report([10, 10, 10, 10], [5, 5, -1, -1])
        warnings = detect_overfitting(report)
        self.assertTrue(any(w.startswith("W3") for w in warnings))

    def test_empty_report(self):
        report = self._report([], [])
        self.assertEqual(detect_overfitting(report), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
