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

    def test_invalid_min_score(self):
        with self.assertRaises(ValueError):
            RAGPipeline(self.kb, min_score=-1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
