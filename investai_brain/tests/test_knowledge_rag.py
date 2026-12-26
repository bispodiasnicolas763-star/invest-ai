"""Testes da KnowledgeBase e do RAG."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_brain.knowledge import (
    KnowledgeBase,
    chunk_text,
    tokenize,
)
from investai_brain.rag import RAGPipeline
from investai_core.errors import ValidationError
from investai_core.storage import Database

DOC = (
    "O Risco Gate e obrigatorio para toda abertura simulada.\n\n"
    "A execucao financeira real permanece desativada. O investidor "
    "humano decide. Os indicadores de tendencia usam medias moveis "
    "de 5 e 20 periodos.\n\n"
    "O backtest usa taxas de 0.1 por cento e slippage de 0.05 por "
    "cento por operacao."
)


class TestTokenizeAndChunk(unittest.TestCase):
    def test_tokenize_removes_stopwords(self):
        tokens = tokenize("O Risco Gate e obrigatorio para tudo")
        self.assertIn("risco", tokens)
        self.assertIn("gate", tokens)
        self.assertNotIn("o", tokens)
        self.assertNotIn("para", tokens)

    def test_tokenize_empty(self):
        self.assertEqual(tokenize(""), [])
        self.assertEqual(tokenize("!!! ???"), [])

    def test_chunk_by_paragraph(self):
        chunks = chunk_text(DOC, max_chars=600)
        self.assertEqual(len(chunks), 3)

    def test_chunk_splits_long_paragraph(self):
        text = "palavra " * 200  # ~1400 chars
        chunks = chunk_text(text, max_chars=200)
        self.assertGreater(len(chunks), 1)
        for piece in chunks:
            self.assertLessEqual(len(piece), 200)


    def test_chunk_text_validates_max_chars(self):
        for value in (True, 0, -1, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                chunk_text("texto", max_chars=value)
        with self.assertRaises(ValidationError):
            chunk_text(object())

    def test_chunk_empty(self):
        self.assertEqual(chunk_text("   "), [])


class TestKnowledgeBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kb = KnowledgeBase(Database(Path(self.tmp.name) / "kb.db"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_and_get_document(self):
        doc_id = self.kb.add_document(
            "Risco", "projeto/RELATORIO.md", DOC, kind="research"
        )
        document = self.kb.document(doc_id)
        self.assertEqual(document.title, "Risco")
        self.assertEqual(document.kind, "research")
        self.assertEqual(document.chunk_count, 3)

    def test_add_empty_rejected(self):
        with self.assertRaises(ValidationError):
            self.kb.add_document("x", "s", "   ")
        with self.assertRaises(ValidationError):
            self.kb.add_document("", "s", DOC)


    def test_search_validates_query_and_top_k(self):
        with self.assertRaises(ValidationError):
            self.kb.search(object())
        for value in (True, 0, -1, 101, 1.5):
            with self.subTest(top_k=value), self.assertRaises(ValueError):
                self.kb.search("risco", top_k=value)

    def test_document_metadata_and_size_are_validated(self):
        with self.assertRaises(ValidationError):
            self.kb.add_document("titulo", "", DOC)
        with self.assertRaises(ValidationError):
            self.kb.add_document("titulo", "source", DOC, kind=object())
        with self.assertRaises(ValidationError):
            self.kb.add_document("titulo", "source", "x" * 2_000_001)

    def test_search_finds_relevant(self):
        self.kb.add_document("Risco", "fonte-a", DOC)
        results = self.kb.search("abertura simulada risco gate")
        self.assertGreater(len(results), 0)
        chunk, score, document = results[0]
        self.assertGreater(score, 0)
        self.assertIn("Risco Gate", chunk.text)
        self.assertEqual(document.title, "Risco")

    def test_search_irrelevant_returns_low_or_empty(self):
        self.kb.add_document("Risco", "fonte-a", DOC)
        results = self.kb.search("astronauta foguete marte")
        for _, score, _ in results:
            self.assertLess(score, 0.15)

    def test_search_empty_kb(self):
        self.assertEqual(self.kb.search("qualquer coisa"), [])

    def test_search_empty_query(self):
        self.kb.add_document("Risco", "fonte-a", DOC)
        self.assertEqual(self.kb.search("!!!"), [])

    def test_remove_document(self):
        doc_id = self.kb.add_document("Risco", "fonte-a", DOC)
        removed = self.kb.remove_document(doc_id)
        self.assertEqual(removed, 3)
        self.assertIsNone(self.kb.document(doc_id))
        self.assertEqual(self.kb.search("risco gate"), [])

    def test_documents_listing(self):
        self.kb.add_document("A", "s1", "conteudo um aqui")
        self.kb.add_document("B", "s2", "conteudo dois ali")
        titles = [d.title for d in self.kb.documents()]
        self.assertEqual(titles, ["A", "B"])


class TestRAG(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kb = KnowledgeBase(Database(Path(self.tmp.name) / "kb.db"))
        self.rag = RAGPipeline(self.kb)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sem_evidencia(self):
        answer = self.rag.answer("o que e o risco gate?")
        self.assertFalse(answer.grounded)
        self.assertEqual(answer.method, "SEM_EVIDENCIA")
        self.assertIn("SEM_EVIDENCIA", answer.answer)
        self.assertEqual(answer.citations, ())

    def test_grounded_answer_with_citations(self):
        self.kb.add_document("Risco", "RELATORIO.md", DOC)
        answer = self.rag.answer("risco gate abertura simulada")
        self.assertTrue(answer.grounded)
        self.assertEqual(answer.method, "EXTRATIVO")
        self.assertGreaterEqual(len(answer.citations), 1)
        self.assertIn("Risco Gate", answer.answer)
        for citation in answer.citations:
            self.assertTrue(citation.source)

    def test_answer_is_extracted_not_invented(self):
        self.kb.add_document("Risco", "RELATORIO.md", DOC)
        answer = self.rag.answer("taxas slippage backtest")
        # resposta vem literalmente de um trecho do documento
        self.assertTrue(
            any(
                answer.answer[:40] in chunk.text
                for chunk, _, _ in
                self.kb.search("taxas slippage backtest", top_k=5)
            )
        )

    def test_answer_truncated(self):
        rag = RAGPipeline(self.kb, max_answer_chars=50)
        self.kb.add_document("X", "s", DOC)
        answer = self.rag.answer("risco gate")
        self.assertLessEqual(len(answer.answer), 55)

    def test_to_dict_serializable(self):
        import json

        self.kb.add_document("Risco", "RELATORIO.md", DOC)
        answer = self.rag.answer("risco gate")
        payload = json.dumps(answer.to_dict())
        self.assertIn("citations", payload)


    def test_invalid_query_and_top_k_are_rejected(self):
        for value in (True, 0, -1, 101, 1.5):
            with self.subTest(top_k=value), self.assertRaises(ValueError):
                self.rag.answer("consulta", top_k=value)
        with self.assertRaises(ValueError):
            self.rag.answer("   ")

    def test_constructor_rejects_non_finite_limits(self):
        with self.assertRaises(ValueError):
            RAGPipeline(self.kb, min_score=float("nan"))
        with self.assertRaises(ValueError):
            RAGPipeline(self.kb, max_answer_chars=True)

    def test_invalid_min_score(self):
        with self.assertRaises(ValueError):
            RAGPipeline(self.kb, min_score=-1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

class TestKnowledgeGovernance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kb = KnowledgeBase(Database(Path(self.tmp.name) / "kb.db"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_metadata_hash_and_deduplication(self):
        metadata = {
            "source_type": "RESEARCH_PAPER",
            "published_at": "2026-01-01T00:00:00+00:00",
            "effective_from": "2026-01-01T00:00:00+00:00",
            "trust_tier": "MEDIUM",
            "language": "pt-BR",
            "tags": ["quant", "risk", "quant"],
            "extra": {"review": "manual"},
        }
        first = self.kb.add_document("Paper", "doi:example", DOC, metadata=metadata)
        second = self.kb.add_document(
            "Duplicado", "outra-fonte", DOC, metadata=metadata, deduplicate=True
        )
        self.assertEqual(first, second)
        document = self.kb.document(first)
        self.assertEqual(len(document.content_hash), 64)
        self.assertEqual(document.source_type, "RESEARCH_PAPER")
        self.assertEqual(document.trust_tier, "MEDIUM")
        self.assertEqual(document.tags, ("quant", "risk"))

    def test_invalid_timezone_and_unknown_metadata_rejected(self):
        for metadata in (
            {"published_at": "2026-01-01T00:00:00"},
            {"unknown_field": "x"},
            {"trust_tier": "TRUST_ME"},
            {"effective_from": "2026-02-01T00:00:00Z",
             "effective_until": "2026-01-01T00:00:00Z"},
        ):
            with self.subTest(metadata=metadata), self.assertRaises(ValidationError):
                self.kb.add_document("x", "s", DOC, metadata=metadata)

    def test_expired_and_future_documents_are_not_retrieved(self):
        from datetime import datetime, timezone
        self.kb.add_document(
            "Futuro", "s1", DOC,
            metadata={"effective_from": "2030-01-01T00:00:00Z"},
        )
        self.kb.add_document(
            "Expirado", "s2", DOC,
            metadata={"effective_until": "2020-01-01T00:00:00Z"},
        )
        results = self.kb.search(
            "risco gate", as_of=datetime(2026, 1, 1, tzinfo=timezone.utc)
        )
        self.assertEqual(results, [])

    def test_superseded_and_retracted_docs_leave_default_search(self):
        old = self.kb.add_document("Old", "s1", DOC)
        new = self.kb.add_document("New", "s2", DOC + " Revisao atualizada.")
        self.kb.supersede_document(old, new)
        self.assertEqual(self.kb.document(old).status, "SUPERSEDED")
        self.kb.retract_document(new, "Fonte corrigida pelo editor")
        self.assertEqual(self.kb.document(new).status, "RETRACTED")
        self.assertEqual(self.kb.search("risco gate"), [])

    def test_retraction_requires_reason_and_cannot_be_reversed(self):
        doc_id = self.kb.add_document("Doc", "s", DOC)
        with self.assertRaises(ValidationError):
            self.kb.retract_document(doc_id, " ")
        self.kb.retract_document(doc_id, "Retirado")
        with self.assertRaises(ValidationError):
            self.kb.set_document_status(doc_id, "CURRENT")

    def test_rag_citation_carries_provenance(self):
        self.kb.add_document(
            "Paper", "doi:123", DOC,
            metadata={"source_type": "PAPER", "trust_tier": "HIGH", "tags": ["risk"]},
        )
        answer = RAGPipeline(self.kb).answer("risco gate abertura")
        citation = answer.to_dict()["citations"][0]
        self.assertEqual(citation["source_type"], "PAPER")
        self.assertEqual(citation["trust_tier"], "HIGH")
        self.assertEqual(len(citation["content_hash"]), 64)

    def test_metadata_rejects_wrong_shapes_and_oversized_extra(self):
        invalid = [
            {"source_type": None},
            {"language": "x" * 25},
            {"tags": "risk"},
            {"tags": [""]},
            {"extra": []},
            {"extra": {"blob": "x" * 33_000}},
            {"published_at": "not-a-date"},
            {"published_at": " "},
        ]
        for metadata in invalid:
            with self.subTest(metadata=metadata), self.assertRaises(ValidationError):
                self.kb.add_document("Bad", "source", DOC, metadata=metadata)

    def test_find_duplicate_status_filter_and_validation(self):
        from datetime import datetime, timezone
        text = "A estrategia usa validacao temporal walk forward."
        doc_id = self.kb.add_document("Atual", "s1", text)
        self.assertEqual(self.kb.find_duplicate(text).id, doc_id)
        self.kb.retract_document(doc_id, "Retirado")
        self.assertIsNone(self.kb.find_duplicate(text))
        self.assertEqual(self.kb.find_duplicate(text, current_only=False).id, doc_id)
        with self.assertRaises(ValidationError):
            self.kb.find_duplicate(" ")

    def test_supersede_validation_and_document_listing(self):
        old = self.kb.add_document("Old", "s1", DOC)
        current = self.kb.add_document("Current", "s2", DOC + " Nova versao.")
        with self.assertRaises(ValidationError):
            self.kb.supersede_document(old, old)
        with self.assertRaises(ValidationError):
            self.kb.supersede_document(old, "missing")
        self.kb.supersede_document(old, current)
        self.assertEqual([d.id for d in self.kb.documents(include_non_current=False)], [current])
        self.assertEqual(self.kb.document_metadata(old)["superseded_by"], current)

    def test_invalid_status_search_and_missing_document(self):
        from datetime import datetime
        with self.assertRaises(ValidationError):
            self.kb.set_document_status("missing", "RETRACTED", reason="x")
        with self.assertRaises(ValidationError):
            self.kb.set_document_status("missing", "WRONG")
        with self.assertRaises(ValueError):
            self.kb.search("risk", statuses=[])
        with self.assertRaises(ValueError):
            self.kb.search("risk", statuses=[[]])
        with self.assertRaises(ValidationError):
            self.kb.search("risk", as_of=datetime(2026, 1, 1))
        self.assertIsNone(self.kb.document_metadata("missing"))

    def test_restricted_status_search_can_include_superseded(self):
        old = self.kb.add_document("Old", "s1", DOC)
        new = self.kb.add_document("New", "s2", DOC + " Current version.")
        self.kb.supersede_document(old, new)
        found = self.kb.search("risco gate", statuses=("SUPERSEDED",))
        self.assertTrue(found)
        self.assertEqual(found[0][2].id, old)

    def test_legacy_schema_is_backfilled_idempotently(self):
        import sqlite3
        path = Path(self.tmp.name) / "legacy.db"
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE kb_documents (id TEXT PRIMARY KEY,title TEXT,source TEXT,kind TEXT,created_at TEXT)")
        con.execute("CREATE TABLE kb_chunks (id TEXT PRIMARY KEY,doc_id TEXT,position INTEGER,text TEXT)")
        con.execute("INSERT INTO kb_documents VALUES ('old','Old','legacy','research','2026-01-01T00:00:00+00:00')")
        con.execute("INSERT INTO kb_chunks VALUES ('chunk','old',0,'conteudo legado de pesquisa')")
        con.commit()
        con.close()
        upgraded = KnowledgeBase(Database(path))
        metadata = upgraded.document_metadata("old")
        self.assertEqual(metadata["status"], "CURRENT")
        self.assertEqual(len(metadata["content_hash"]), 64)
        # Reabrir nao duplica metadados nem altera o hash.
        reopened = KnowledgeBase(Database(path))
        self.assertEqual(reopened.document_metadata("old")["content_hash"], metadata["content_hash"])

    def test_concurrent_deduplication_is_atomic(self):
        from concurrent.futures import ThreadPoolExecutor
        text = "Documento idempotente para conhecimento quantitativo compartilhado."
        with ThreadPoolExecutor(max_workers=8) as pool:
            ids = list(pool.map(
                lambda i: self.kb.add_document(
                    f"doc-{i}", f"source-{i}", text, deduplicate=True
                ), range(16)
            ))
        self.assertEqual(len(set(ids)), 1)
        self.assertEqual(len(self.kb.documents()), 1)
