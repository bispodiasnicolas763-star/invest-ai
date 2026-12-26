"""Testes do laboratorio de estrategias e reproducibilidade."""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from investai_core.contracts import Bar
from investai_core.errors import ValidationError
from investai_core.storage import Database
from investai_quant.lab import StrategyLab
from investai_quant.validation import holm_adjust
from investai_quant.walkforward import WFConfig

UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)


def rising_bars(n=100):
    bars = []
    price = 100.0
    for i in range(n):
        close = price + 0.5 + (i % 3) * 0.05
        bars.append(Bar(
            symbol="BTCUSDT", timeframe="1h",
            open_time=START + timedelta(hours=i),
            open=price, high=close + 0.2, low=price - 0.1,
            close=close, volume=10.0,
        ))
        price = close
    return bars


class TestStrategyLab(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lab = StrategyLab(Database(Path(self.tmp.name) / "lab.db"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_candidate_registry_is_idempotent_and_allowlisted(self):
        first = self.lab.register_candidate("MA baseline", "ma_cross", {"fast": 3, "slow": 8})
        second = self.lab.register_candidate("Different label", "ma_cross", {"slow": 8, "fast": 3})
        self.assertEqual(first.id, second.id)
        self.assertEqual(first.status, "RESEARCH_ONLY")
        with self.assertRaises(ValidationError):
            self.lab.register_candidate("Bad", "arbitrary.python.Class", {})
        with self.assertRaises(ValidationError):
            self.lab.register_candidate("Bad params", "ma_cross", {"fast": 20, "slow": 4})

    def test_grid_is_capped_and_registers_distinct_candidates(self):
        candidates = self.lab.generate_grid(
            "ma_cross", {"fast": [3, 4], "slow": [8, 10]}, max_candidates=4
        )
        self.assertEqual(len(candidates), 4)
        self.assertEqual(len({c.config_hash for c in candidates}), 4)
        with self.assertRaises(ValidationError):
            self.lab.generate_grid("ma_cross", {"fast": list(range(10)), "slow": [20]}, max_candidates=5)

    def test_walkforward_experiment_is_persisted_and_idempotent(self):
        candidate = self.lab.register_candidate("MA rising", "ma_cross", {"fast": 3, "slow": 8})
        config = WFConfig(train_bars=30, test_bars=10)
        bars = rising_bars(100)
        first = self.lab.evaluate(candidate.id, bars, config)
        second = self.lab.evaluate(candidate.id, bars, config)
        self.assertEqual(first.id, second.id)
        self.assertEqual(first.dataset_hash, second.dataset_hash)
        self.assertEqual(first.execution, "DISABLED")
        self.assertIn(first.status, {"REVIEW_REQUIRED", "REJECTED_BY_HEURISTIC", "INSUFFICIENT_EVIDENCE"})
        self.assertEqual(first.walkforward["window_count"], 7)
        self.assertEqual(len(first.dataset_hash), 64)
        self.assertEqual(len(self.lab.experiments(candidate.id)), 1)

    def test_insufficient_data_does_not_become_review_ready(self):
        lab = StrategyLab(
            Database(Path(self.tmp.name) / "small.db"), minimum_windows=4
        )
        candidate = lab.register_candidate("MA", "ma_cross", {"fast": 3, "slow": 8})
        result = lab.evaluate(candidate.id, rising_bars(40), WFConfig(20, 10))
        self.assertEqual(result.status, "INSUFFICIENT_EVIDENCE")

    def test_dataset_rejects_mixed_symbol_and_duplicate_time(self):
        candidate = self.lab.register_candidate("MA", "ma_cross", {"fast": 3, "slow": 8})
        bars = rising_bars(60)
        mixed = list(bars)
        mixed[-1] = Bar(
            symbol="ETHUSDT", timeframe="1h", open_time=mixed[-1].open_time,
            open=mixed[-1].open, high=mixed[-1].high, low=mixed[-1].low,
            close=mixed[-1].close, volume=mixed[-1].volume,
        )
        with self.assertRaises(ValidationError):
            self.lab.evaluate(candidate.id, mixed, WFConfig(20, 10))
        duplicate = list(bars)
        duplicate[-1] = duplicate[-2]
        with self.assertRaises(ValidationError):
            self.lab.evaluate(candidate.id, duplicate, WFConfig(20, 10))

    def test_compare_requires_identical_dataset(self):
        a = self.lab.register_candidate("A", "ma_cross", {"fast": 3, "slow": 8})
        b = self.lab.register_candidate("B", "rsi_reversion", {"period": 5})
        config = WFConfig(30, 10)
        bars = rising_bars(100)
        ea = self.lab.evaluate(a.id, bars, config)
        eb = self.lab.evaluate(b.id, bars, config)
        ordered = self.lab.compare([ea.id, eb.id])
        self.assertEqual({item.id for item in ordered}, {ea.id, eb.id})
        other = self.lab.evaluate(a.id, rising_bars(101), config)
        with self.assertRaises(ValidationError):
            self.lab.compare([ea.id, other.id])
        protocol_mismatch = self.lab.evaluate(a.id, bars, WFConfig(40, 10))
        with self.assertRaises(ValidationError):
            self.lab.compare([ea.id, protocol_mismatch.id])

    def test_purged_embargoed_walkforward_is_recorded_in_protocol(self):
        candidate = self.lab.register_candidate("Purge MA", "ma_cross", {"fast": 3, "slow": 8})
        result = self.lab.evaluate(
            candidate.id, rising_bars(120),
            WFConfig(train_bars=30, test_bars=10, purge_bars=2, embargo_bars=3),
        )
        self.assertEqual(result.walkforward["windows"][0]["purged_bars"], 2)
        self.assertEqual(result.walkforward["windows"][0]["embargo_bars"], 3)
        self.assertNotEqual(
            result.protocol_hash,
            self.lab.evaluate(candidate.id, rising_bars(120), WFConfig(30, 10)).protocol_hash,
        )

    def test_nested_walkforward_selects_inside_and_scores_outer_oos(self):
        a = self.lab.register_candidate("Nested MA", "ma_cross", {"fast": 3, "slow": 8})
        b = self.lab.register_candidate("Nested RSI", "rsi_reversion", {"period": 5})
        bars = rising_bars(240)
        result = self.lab.evaluate_nested(
            [a.id, b.id], bars,
            outer_config=WFConfig(60, 20, purge_bars=2, embargo_bars=2),
            inner_config=WFConfig(20, 10, purge_bars=1, embargo_bars=1),
            minimum_inner_windows=2,
        )
        self.assertEqual(result.status, "NESTED_OOS_COMPLETE")
        self.assertGreaterEqual(result.report["completed_outer_folds"], 2)
        self.assertFalse(result.report["outer_test_used_for_selection"])
        self.assertIsNone(result.report["automatic_winner"])
        self.assertEqual(self.lab.nested_experiment(result.id).id, result.id)
        self.assertEqual(self.lab.candidate(a.id).status, "RESEARCH_ONLY")
        self.assertEqual(self.lab.candidate(b.id).status, "RESEARCH_ONLY")

    def test_multiple_testing_comparison_is_persisted_and_never_promotes(self):
        a = self.lab.register_candidate("A", "ma_cross", {"fast": 3, "slow": 8})
        b = self.lab.register_candidate("B", "rsi_reversion", {"period": 5})
        bars = rising_bars(180)
        config = WFConfig(train_bars=30, test_bars=10, purge_bars=1, embargo_bars=1)
        ea = self.lab.evaluate(a.id, bars, config)
        eb = self.lab.evaluate(b.id, bars, config)
        result = self.lab.compare_experiments(
            [ea.id, eb.id], resamples=200, block_size=2,
            minimum_windows=8, seed=11,
        )
        repeated = self.lab.compare_experiments(
            [ea.id, eb.id], resamples=200, block_size=2,
            minimum_windows=8, seed=11,
        )
        self.assertEqual(result.id, repeated.id)
        self.assertEqual(result.status, "EXPLORATORY_REVIEW")
        self.assertEqual(len(result.report["results"]), 2)
        self.assertIsNone(result.report["automatic_winner"])
        self.assertEqual(self.lab.comparison(result.id).id, result.id)
        self.assertEqual(self.lab.candidate(a.id).status, "RESEARCH_ONLY")

    def test_holm_adjustment_is_monotonic_and_validated(self):
        adjusted = holm_adjust({"a": 0.01, "b": 0.04, "c": 0.03})
        self.assertAlmostEqual(adjusted["a"], 0.03)
        self.assertGreaterEqual(adjusted["b"], adjusted["c"])
        with self.assertRaises(ValueError):
            holm_adjust({"a": float("nan")})

    def test_candidate_is_never_automatically_promoted(self):
        candidate = self.lab.register_candidate("MA", "ma_cross", {"fast": 3, "slow": 8})
        result = self.lab.evaluate(candidate.id, rising_bars(100), WFConfig(30, 10))
        self.assertEqual(self.lab.candidate(candidate.id).status, "RESEARCH_ONLY")
        self.assertEqual(result.to_dict()["promotion"], "NOT_AUTOMATICALLY_ALLOWED")

    def test_candidate_and_experiment_validation_edges(self):
        with self.assertRaises(ValueError):
            StrategyLab(Database(Path(self.tmp.name) / "bad.db"), minimum_windows=True)
        with self.assertRaises(ValueError):
            StrategyLab(Database(Path(self.tmp.name) / "bad2.db"), minimum_positive_ratio=1.1)
        with self.assertRaises(ValueError):
            StrategyLab(Database(Path(self.tmp.name) / "bad3.db"), minimum_average_oos_return=float("nan"))
        with self.assertRaises(ValidationError):
            self.lab.register_candidate("x", [], {})
        with self.assertRaises(ValidationError):
            self.lab.register_candidate("x", "ma_cross", [])
        with self.assertRaises(ValidationError):
            self.lab.register_candidate("x", "ma_cross", {f"p{i}": i for i in range(17)})
        with self.assertRaises(ValidationError):
            self.lab.register_candidate("x", "ma_cross", {"fast": object()})

    def test_grid_and_compare_input_validation(self):
        with self.assertRaises(ValidationError):
            self.lab.generate_grid("unknown", {"x": [1]})
        with self.assertRaises(ValidationError):
            self.lab.generate_grid("ma_cross", {})
        with self.assertRaises(ValidationError):
            self.lab.generate_grid("ma_cross", {"fast": []})
        with self.assertRaises(ValidationError):
            self.lab.generate_grid("ma_cross", {"fast": [3]}, max_candidates=0)
        with self.assertRaises(ValidationError):
            self.lab.generate_grid("ma_cross", {"fast": [3]}, name_prefix=[])
        for ids in ([], ["same", "same"], ["unknown"], [object()]):
            with self.subTest(ids=ids), self.assertRaises(ValidationError):
                self.lab.compare(ids)

    def test_evaluation_rejects_invalid_dataset_cost_and_cash(self):
        candidate = self.lab.register_candidate("MA", "ma_cross", {"fast": 3, "slow": 8})
        config = WFConfig(30, 10)
        with self.assertRaises(ValidationError):
            self.lab.evaluate("missing", rising_bars(100), config)
        with self.assertRaises(ValidationError):
            self.lab.evaluate(candidate.id, [object()], config)
        with self.assertRaises(ValidationError):
            self.lab.evaluate(candidate.id, rising_bars(100), object())
        with self.assertRaises(ValidationError):
            self.lab.evaluate(candidate.id, rising_bars(100), config, cost_model=object())
        with self.assertRaises(ValidationError):
            self.lab.evaluate(candidate.id, rising_bars(100), config, initial_cash=float("inf"))

    def test_candidate_registration_is_atomic_under_concurrency(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=8) as pool:
            candidates = list(pool.map(
                lambda _: self.lab.register_candidate(
                    "MA same", "ma_cross", {"fast": 3, "slow": 8}
                ), range(16)
            ))
        self.assertEqual(len({candidate.id for candidate in candidates}), 1)
        self.assertEqual(len(self.lab.candidates()), 1)


    def test_experiment_creation_is_idempotent_under_concurrency(self):
        from concurrent.futures import ThreadPoolExecutor
        candidate = self.lab.register_candidate("MA", "ma_cross", {"fast": 3, "slow": 8})
        bars = rising_bars(100)
        config = WFConfig(30, 10)
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(
                lambda _: self.lab.evaluate(candidate.id, bars, config), range(12)
            ))
        self.assertEqual(len({item.id for item in results}), 1)
        self.assertEqual(len(self.lab.experiments(candidate.id)), 1)
