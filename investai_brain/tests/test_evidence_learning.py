"""Testes do EvidenceLedger, OutcomeLearner e ModelRegistry."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_brain.evidence import EvidenceLedger
from investai_brain.learning import OutcomeLearner
from investai_brain.model_management import ModelRegistry
from investai_core.errors import ValidationError
from investai_core.storage import Database


class TestEvidenceLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "brain.db")
        self.ledger = EvidenceLedger(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_record_and_get(self):
        evidence_id = self.ledger.record(
            "Gate obrigatorio", "relatorio", 0.9,
            meta={"signal": "ma_cross"},
        )
        evidence = self.ledger.get(evidence_id)
        self.assertEqual(evidence.claim, "Gate obrigatorio")
        self.assertEqual(evidence.confidence, 0.9)
        self.assertEqual(evidence.meta["signal"], "ma_cross")

    def test_record_validation(self):
        with self.assertRaises(ValidationError):
            self.ledger.record("", "fonte", 0.5)
        with self.assertRaises(ValidationError):
            self.ledger.record("claim", "", 0.5)
        with self.assertRaises(ValidationError):
            self.ledger.record("claim", "fonte", 1.5)
        with self.assertRaises(ValidationError):
            self.ledger.record("claim", "fonte", -0.1)

    def test_evaluate_and_score(self):
        evidence_id = self.ledger.record("c", "f", 0.8)
        evidence = self.ledger.get(evidence_id)
        # sem avaliacao: confianca x 0.5 (desconhecido)
        self.assertAlmostEqual(
            EvidenceLedger.score(evidence, []), 0.4
        )
        self.ledger.evaluate(evidence_id, 1.0, note="acertou")
        evaluations = self.ledger.evaluations(evidence_id)
        self.assertEqual(len(evaluations), 1)
        self.assertEqual(evaluations[0]["score"], 1.0)
        self.assertAlmostEqual(
            EvidenceLedger.score(evidence, evaluations), 0.8
        )

    def test_evaluate_invalid(self):
        evidence_id = self.ledger.record("c", "f", 0.5)
        with self.assertRaises(ValidationError):
            self.ledger.evaluate(evidence_id, 2.0)
        with self.assertRaises(ValidationError):
            self.ledger.evaluate("ev_inexistente", 0.5)

    def test_list_filter_by_source(self):
        self.ledger.record("a", "fonte-x", 0.5)
        self.ledger.record("b", "fonte-y", 0.5)
        self.assertEqual(len(self.ledger.list()), 2)
        only_x = self.ledger.list(source="fonte-x")
        self.assertEqual(len(only_x), 1)
        self.assertEqual(only_x[0].claim, "a")

    def test_summary(self):
        id1 = self.ledger.record("a", "x", 0.5)
        self.ledger.record("b", "x", 0.7)
        self.ledger.evaluate(id1, 0.8)
        summary = self.ledger.summary()
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["evaluated"], 1)
        self.assertEqual(summary["pending"], 1)


class TestOutcomeLearner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "brain.db")
        self.ledger = EvidenceLedger(self.db)
        self.learner = OutcomeLearner(self.db, alpha=0.5)

    def tearDown(self):
        self.tmp.cleanup()

    def test_invalid_alpha(self):
        with self.assertRaises(ValueError):
            OutcomeLearner(self.db, alpha=0)

    def test_observe_updates_ema(self):
        self.learner.observe("ma_cross", 1.0)
        first = self.learner.weights()["ma_cross"]
        self.assertEqual(first, 1.0)
        self.learner.observe("ma_cross", 0.0)
        second = self.learner.weights()["ma_cross"]
        # alpha=0.5 => 0.5*0 + 0.5*1 = 0.5
        self.assertAlmostEqual(second, 0.5)

    def test_observe_validation(self):
        with self.assertRaises(ValidationError):
            self.learner.observe("", 0.5)
        with self.assertRaises(ValidationError):
            self.learner.observe("s", 1.5)

    def test_learn_from_ledger_idempotent(self):
        ev1 = self.ledger.record(
            "sinal bom", "test", 0.9, meta={"signal": "ma_cross"}
        )
        self.ledger.evaluate(ev1, 1.0)
        learned = self.learner.learn_from_ledger(self.ledger)
        self.assertEqual(learned, 1)
        # segunda chamada: nada novo
        self.assertEqual(self.learner.learn_from_ledger(self.ledger), 0)
        stats = self.learner.weights()
        self.assertAlmostEqual(stats["ma_cross"], 1.0)

    def test_learn_ignores_evidence_without_signal(self):
        ev = self.ledger.record("sem sinal", "test", 0.9)
        self.ledger.evaluate(ev, 1.0)
        self.assertEqual(
            self.learner.learn_from_ledger(self.ledger), 0
        )
        self.assertEqual(self.learner.weights(), {})

    def test_learn_ignores_unevaluated(self):
        self.ledger.record(
            "ainda nao", "test", 0.9, meta={"signal": "rsi"}
        )
        self.assertEqual(
            self.learner.learn_from_ledger(self.ledger), 0
        )

    def test_recommend(self):
        for _ in range(3):
            self.learner.observe("bom_sinal", 0.9)
            self.learner.observe("ruim_sinal", 0.1)
        result = self.learner.recommend(min_count=3, min_weight=0.5)
        self.assertEqual(result, ["bom_sinal"])


class TestModelRegistry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.registry = ModelRegistry(
            Database(Path(self.tmp.name) / "brain.db")
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_register_and_version_bump(self):
        first = self.registry.register(
            "advisor_rules", "rules", {"version": 1}
        )
        second = self.registry.register(
            "advisor_rules", "rules", {"version": 2}
        )
        self.assertEqual(first.version, 1)
        self.assertEqual(second.version, 2)
        self.assertEqual(second.status, "CANDIDATE")

    def test_promote_and_single_active(self):
        self.registry.register("m", "kind-a", {})
        self.registry.register("m", "kind-a", {})
        active = self.registry.promote("m", version=2)
        self.assertEqual(active.status, "ACTIVE")
        # promover a v1 despromove a v2
        older = self.registry.promote("m", version=1)
        self.assertEqual(older.status, "ACTIVE")
        latest = self.registry.get("m")
        self.assertEqual(latest.status, "DEPRECATED")

    def test_promote_other_kind_untouched(self):
        self.registry.register("a", "kind-a", {})
        self.registry.register("b", "kind-b", {})
        self.registry.promote("a")
        self.registry.promote("b")
        self.assertEqual(self.registry.get("a").status, "ACTIVE")
        self.assertEqual(self.registry.get("b").status, "ACTIVE")

    def test_deprecate(self):
        self.registry.register("m", "k", {})
        card = self.registry.deprecate("m")
        self.assertEqual(card.status, "DEPRECATED")

    def test_invalid_status(self):
        with self.assertRaises(ValidationError):
            self.registry.register("m", "k", {}, status="MILAGRE")

    def test_get_missing(self):
        self.assertIsNone(self.registry.get("fantasma"))

    def test_list_filter(self):
        self.registry.register("a", "k1", {})
        self.registry.register("b", "k2", {})
        self.assertEqual(len(self.registry.list_models()), 2)
        self.assertEqual(
            len(self.registry.list_models(kind="k1")), 1
        )
        self.assertEqual(
            len(self.registry.list_models(status="ACTIVE")), 0
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
