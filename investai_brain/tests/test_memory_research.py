"""Testes da memoria episodica e do indexador de pesquisa."""

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_brain.knowledge import KnowledgeBase
from investai_brain.memory import EpisodicMemory
from investai_brain.research import ResearchIndexer
from investai_core.clock import FrozenClock
from investai_core.errors import ValidationError
from investai_core.storage import Database

UTC = timezone.utc
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


class TestEpisodicMemory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = FrozenClock(NOW)
        self.memory = EpisodicMemory(
            Database(Path(self.tmp.name) / "brain.db"),
            clock=self.clock,
            half_life_hours=24.0,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_remember_and_recall(self):
        self.memory.remember("note", "estudo sobre risco", 0.8)
        self.memory.remember("note", "outro conteudo", 0.3)
        results = self.memory.recall()
        self.assertEqual(len(results), 2)
        # maior saliencia primeiro
        self.assertIn("risco", results[0]["content"])
        self.assertGreater(results[0]["score"], results[1]["score"])

    def test_remember_accepts_dict(self):
        memory_id = self.memory.remember(
            "advisory", {"symbol": "BTCUSDT"}, 0.5
        )
        self.assertTrue(memory_id.startswith("mem_"))
        results = self.memory.recall()
        self.assertIn("BTCUSDT", results[0]["content"])

    def test_validation(self):
        with self.assertRaises(ValidationError):
            self.memory.remember("", "texto", 0.5)
        with self.assertRaises(ValidationError):
            self.memory.remember("k", "texto", 1.5)
        with self.assertRaises(ValidationError):
            self.memory.remember("k", "   ", 0.5)

    def test_decay_with_time(self):
        self.memory.remember("note", "antigo evento", 1.0)
        before = self.memory.recall()[0]["score"]
        self.clock.advance(24 * 3600)  # 1 meia-vida
        after = self.memory.recall()[0]["score"]
        self.assertAlmostEqual(after, before * 0.5, places=6)

    def test_recall_filter_kind_and_query(self):
        self.memory.remember("note", "aprendi risco gate", 0.9)
        self.memory.remember("advisory", "compra sugerida", 0.9)
        self.assertEqual(len(self.memory.recall(kind="note")), 1)
        hits = self.memory.recall(query="RISCO")
        self.assertEqual(len(hits), 1)
        self.assertIn("risco gate", hits[0]["content"])

    def test_forget_removes_decayed(self):
        self.memory.remember("note", "vazio no tempo", 0.1)
        self.clock.advance(24 * 3600 * 10)  # 10 meias-vidas
        removed = self.memory.forget(min_score=0.05)
        self.assertEqual(removed, 1)
        self.assertEqual(self.memory.count(), 0)

    def test_forget_keeps_fresh(self):
        self.memory.remember("note", "importante", 0.9)
        self.assertEqual(self.memory.forget(min_score=0.05), 0)
        self.assertEqual(self.memory.count(), 1)


    def test_rejects_non_finite_and_non_json_memory(self):
        for value in (True, float("nan"), float("inf"), 10 ** 1000):
            with self.subTest(value_type=type(value).__name__), self.assertRaises(ValidationError):
                self.memory.remember("note", "text", value)
        with self.assertRaises(ValidationError):
            self.memory.remember("note", {"bad": object()})

    def test_recall_limit_is_validated(self):
        for limit in (True, -1, 1.5):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.memory.recall(limit=limit)

    def test_half_life_must_be_finite(self):
        with self.assertRaises(ValueError):
            EpisodicMemory(
                Database(Path(self.tmp.name) / "nan.db"),
                half_life_hours=float("nan"),
            )

    def test_invalid_half_life(self):
        with self.assertRaises(ValueError):
            EpisodicMemory(
                Database(Path(self.tmp.name) / "x.db"),
                half_life_hours=0,
            )


class TestResearchIndexer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.kb = KnowledgeBase(Database(self.root / "brain.db"))
        self.indexer = ResearchIndexer(self.kb)

    def tearDown(self):
        self.tmp.cleanup()

    def test_index_text(self):
        doc_id = self.indexer.index_text(
            "Nota", "pesquisa/anotacao.md",
            "Conclusao do estudo de backtest.",
        )
        document = self.kb.document(doc_id)
        self.assertEqual(document.kind, "research")

    def test_index_file(self):
        path = self.root / "RELATORIO.md"
        path.write_text(
            "# Relatorio\n\nO Risk Gate bloqueou a operacao.\n",
            encoding="utf-8",
        )
        doc_id = self.indexer.index_file(path)
        document = self.kb.document(doc_id)
        self.assertEqual(document.title, "RELATORIO.md")
        results = self.kb.search("risk gate bloqueou")
        self.assertGreater(len(results), 0)

    def test_index_file_unsupported_type(self):
        path = self.root / "dados.csv"
        path.write_text("a,b\n1,2", encoding="utf-8")
        with self.assertRaises(ValidationError):
            self.indexer.index_file(path)

    def test_index_file_missing(self):
        with self.assertRaises(ValidationError):
            self.indexer.index_file(self.root / "nao.md")

    def test_index_directory(self):
        (self.root / "docs").mkdir()
        (self.root / "docs" / "a.md").write_text(
            "primeiro documento", encoding="utf-8"
        )
        (self.root / "docs" / "b.md").write_text(
            "segundo documento", encoding="utf-8"
        )
        (self.root / "docs" / "c.csv").write_text(
            "nao indexa", encoding="utf-8"
        )
        ids = self.indexer.index_directory(self.root / "docs")
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(self.kb.documents()), 2)

    def test_index_directory_missing(self):
        with self.assertRaises(ValidationError):
            self.indexer.index_directory(self.root / "sumiu")

    def test_top_terms(self):
        terms = self.indexer.top_terms(
            "risco risco gate backtest backtest backtest mercado",
            limit=3,
        )
        self.assertEqual(terms[0], "backtest")
        self.assertEqual(terms[1], "risco")


if __name__ == "__main__":
    unittest.main(verbosity=2)
