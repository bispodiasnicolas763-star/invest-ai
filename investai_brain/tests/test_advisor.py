"""Testes do MarketAdvisor (advisory-only, com citacao e aviso)."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_brain.advisor import MarketAdvisor
from investai_brain.evidence import EvidenceLedger
from investai_brain.knowledge import KnowledgeBase
from investai_brain.learning import OutcomeLearner
from investai_brain.memory import EpisodicMemory
from investai_brain.rag import RAGPipeline
from investai_core.storage import Database


class TestMarketAdvisor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "brain.db")
        self.knowledge = KnowledgeBase(self.db)
        self.ledger = EvidenceLedger(self.db)
        self.learner = OutcomeLearner(self.db)
        self.memory = EpisodicMemory(self.db)
        self.advisor = MarketAdvisor(
            knowledge=self.knowledge,
            ledger=self.ledger,
            learner=self.learner,
            memory=self.memory,
            rag=RAGPipeline(self.knowledge),
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_requires_symbol(self):
        with self.assertRaises(ValueError):
            self.advisor.advise("")

    def test_no_indicators_is_sem_sugestao(self):
        advisory = self.advisor.advise("BTCUSDT")
        self.assertEqual(advisory.suggestion, "SEM_SUGESTAO")
        self.assertEqual(advisory.execution, "DESATIVADA")

    def test_uptrend_suggests_compra(self):
        advisory = self.advisor.advise(
            "BTCUSDT",
            indicators={"ma_fast": 105.0, "ma_slow": 100.0,
                        "rsi": 55.0},
        )
        self.assertEqual(advisory.suggestion, "SUGESTAO_COMPRA")
        self.assertTrue(
            any("MA rapida" in item for item in advisory.rationale)
        )

    def test_downtrend_suggests_venda(self):
        advisory = self.advisor.advise(
            "BTCUSDT",
            indicators={"ma_fast": 95.0, "ma_slow": 100.0,
                        "rsi": 45.0},
        )
        self.assertEqual(advisory.suggestion, "SUGESTAO_VENDA")

    def test_overbought_blocks_compra(self):
        # tendencia de alta mas RSI > 70 => sem sugestao de compra
        advisory = self.advisor.advise(
            "BTCUSDT",
            indicators={"ma_fast": 105.0, "ma_slow": 100.0,
                        "rsi": 75.0},
        )
        self.assertNotEqual(advisory.suggestion, "SUGESTAO_COMPRA")

    def test_oversold_rsi_suggests_compra(self):
        advisory = self.advisor.advise(
            "BTCUSDT",
            indicators={"ma_fast": 98.0, "ma_slow": 100.0,
                        "rsi": 25.0},
        )
        self.assertEqual(advisory.suggestion, "SUGESTAO_COMPRA")

    def test_disclaimers_and_execution_flag(self):
        advisory = self.advisor.advise(
            "BTCUSDT",
            indicators={"ma_fast": 105.0, "ma_slow": 100.0},
        )
        self.assertEqual(advisory.execution, "DESATIVADA")
        joined = " ".join(advisory.disclaimers)
        self.assertIn("SUGESTAO", joined)
        self.assertIn("Risk Gate", joined)

    def test_citations_when_knowledge_present(self):
        self.knowledge.add_document(
            "Analise BTC",
            "pesquisa/btc.md",
            "Bitcoin em tendencia de alta com suporte forte.",
        )
        advisory = self.advisor.advise(
            "BTCUSDT",
            indicators={"ma_fast": 105.0, "ma_slow": 100.0},
            question="bitcoin tendencia suporte",
        )
        self.assertGreaterEqual(len(advisory.citations), 1)
        self.assertIn(
            "Base de conhecimento", " ".join(advisory.rationale)
        )

    def test_no_citation_when_knowledge_empty(self):
        advisory = self.advisor.advise(
            "BTCUSDT",
            indicators={"ma_fast": 105.0, "ma_slow": 100.0},
        )
        self.assertEqual(advisory.citations, [])

    def test_confidence_uses_learned_weight(self):
        # aprende que o sinal e bom (3 observacoes de 1.0 => ema 1.0)
        for _ in range(3):
            self.learner.observe("ma_cross", 1.0)
        with_weight = self.advisor.advise(
            "BTCUSDT",
            indicators={"ma_fast": 105.0, "ma_slow": 100.0},
        )
        # confianca = 0.4*0.5 + 0.6*1.0 = 0.8 > base 0.5
        self.assertGreater(with_weight.confidence, 0.5)
        self.assertAlmostEqual(with_weight.confidence, 0.8, places=6)
        self.assertTrue(
            any("Qualidade aprendida" in item
                for item in with_weight.rationale)
        )

    def test_record_outcome_feeds_ledger_and_learning(self):
        advisory = self.advisor.advise(
            "BTCUSDT",
            indicators={"ma_fast": 105.0, "ma_slow": 100.0},
        )
        evidence_id = self.advisor.record_outcome(
            advisory, outcome_score=1.0, signal="ma_cross"
        )
        self.assertIsNotNone(self.ledger.get(evidence_id))
        evaluations = self.ledger.evaluations(evidence_id)
        self.assertEqual(evaluations[0]["score"], 1.0)
        learned = self.learner.learn_from_ledger(self.ledger)
        self.assertEqual(learned, 1)
        self.assertIn("ma_cross", self.learner.weights())

    def test_advisory_is_remembered(self):
        self.advisor.advise(
            "BTCUSDT",
            indicators={"ma_fast": 105.0, "ma_slow": 100.0},
        )
        memories = self.memory.recall(kind="advisory")
        self.assertEqual(len(memories), 1)
        self.assertIn("BTCUSDT", memories[0]["content"])

    def test_to_dict_serializable(self):
        import json

        advisory = self.advisor.advise("BTCUSDT")
        payload = json.dumps(advisory.to_dict(), default=str)
        self.assertIn("DESATIVADA", payload)

    def test_advisor_has_no_risk_or_execution_api(self):
        """Superficie consultiva: nenhum metodo de autorizar/executar."""
        forbidden = (
            "authorize", "authorize_and_open", "open_position",
            "issue_authorization", "change_limits", "set_limit",
            "record_trade", "write_trade",
        )
        for name in forbidden:
            self.assertFalse(
                hasattr(self.advisor, name),
                f"Advisor nao pode expor {name}()",
            )

    def test_invalid_indicator_values_fail_closed(self):
        invalid_sets = (
            {"ma_fast": float("nan"), "ma_slow": 100.0},
            {"ma_fast": True, "ma_slow": 100.0},
            {"ma_fast": 101.0, "ma_slow": 100.0, "rsi": 101.0},
            {"ma_fast": 101.0, "ma_slow": 0.0},
            {"rsi": 10 ** 10_000},
        )
        for indicators in invalid_sets:
            with self.subTest(indicators=tuple(indicators)):
                with self.assertRaises(ValueError):
                    self.advisor.advise("BTCUSDT", indicators=indicators)

    def test_invalid_symbol_and_indicator_container_rejected(self):
        for symbol in ("", "   ", "BTC USDT", "BTC\nUSDT", "X" * 129):
            with self.subTest(symbol=repr(symbol)):
                with self.assertRaises(ValueError):
                    self.advisor.advise(symbol)
        with self.assertRaises(ValueError):
            self.advisor.advise("BTCUSDT", indicators=[1, 2, 3])

    def test_symbol_is_trimmed_and_normalized(self):
        advisory = self.advisor.advise(" btcusdt ")
        self.assertEqual(advisory.symbol, "BTCUSDT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
