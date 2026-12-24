"""Cadeia completa DATA -> QUANT -> RISK -> BRAIN (contrato final).

Valida que os quatro pacotes se comunicam reais, com:
- risco: abertura simulada autorizada pelo gate legado;
- brain: sugestao consultiva com citacao, evidencia e aprendizado;
- auditoria: cadeia de hash integra;
- guardrail: BRAIN sem nenhum import de risco/execucao.
"""

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import investai_brain
from investai_brain.advisor import MarketAdvisor
from investai_brain.evidence import EvidenceLedger
from investai_brain.guardrail import audit_package
from investai_brain.knowledge import KnowledgeBase
from investai_brain.learning import OutcomeLearner
from investai_brain.memory import EpisodicMemory
from investai_brain.model_management import ModelRegistry
from investai_brain.research import ResearchIndexer
from investai_brain.rag import RAGPipeline
from investai_core.storage import Database
from investai_data.service import DataService, default_registry
from investai_quant.backtest import Backtester
from investai_quant.indicators import ema, rsi
from investai_quant.strategies import MovingAverageCross
from investai_risk.audit import RiskAuditLog
from investai_risk.authorization import RiskAuthorizationService
from simulation.engine import SimulationEngine

END = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


class TestFullChain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_data_quant_risk_brain_end_to_end(self):
        # ---------------- DATA ----------------
        data = DataService(
            registry=default_registry(),
            store=None,  # sem cache nesta cadeia
        )
        fetched = data.fetch(
            "synthetic", "BTCUSDT", "1h",
            limit=100, end_time=END,
        )
        bars = list(fetched.bars)
        self.assertEqual(len(bars), 100)

        # ---------------- QUANT ----------------
        closes = [bar.close for bar in bars]
        fast = ema(closes, 5)
        slow = ema(closes, 20)
        rsi_values = rsi(closes, 14)
        backtest = Backtester(initial_cash=10_000.0).run(
            MovingAverageCross(5, 20), bars,
            symbol="BTCUSDT", timeframe="1h",
        )
        self.assertIn("total_return_percent", backtest.metrics)

        # ---------------- RISK ----------------
        engine = SimulationEngine(
            database_path=str(self.root / "sim.db"),
            initial_balance=10_000.0,
            account_name="CHAIN",
        )
        risk_service = RiskAuthorizationService(engine=engine)
        entry = closes[-1]
        risk_service.authorize_and_open(
            "BTCUSDT", "LONG", 0.01, entry, entry * 0.99
        )
        self.assertEqual(
            len(engine.list_open_positions()), 1
        )

        audit = RiskAuditLog(Database(self.root / "audit.db"))
        audit.record(
            "CHAIN_OPEN",
            {"asset": "BTCUSDT", "mode": "SIMULATION"},
            correlation_id="cadeia-completa",
        )
        ok, problems = audit.verify_chain()
        self.assertTrue(ok, problems)

        # ---------------- BRAIN ----------------
        brain_db = Database(self.root / "brain.db")
        knowledge = KnowledgeBase(brain_db)
        indexer = ResearchIndexer(knowledge)
        indexer.index_text(
            "Premissas do projeto",
            "docs/premissas.md",
            "O Risk Gate e obrigatorio para aberturas simuladas. "
            "A execucao real permanece desativada.",
        )
        ledger = EvidenceLedger(brain_db)
        learner = OutcomeLearner(brain_db)
        memory = EpisodicMemory(brain_db)
        advisor = MarketAdvisor(
            knowledge=knowledge,
            ledger=ledger,
            learner=learner,
            memory=memory,
            rag=RAGPipeline(knowledge),
        )

        advisory = advisor.advise(
            "BTCUSDT",
            indicators={
                "ma_fast": fast[-1],
                "ma_slow": slow[-1],
                "rsi": rsi_values[-1],
            },
            question="risk gate aberturas simuladas",
        )
        # citacao obrigatoria quando ha conhecimento
        self.assertGreaterEqual(len(advisory.citations), 1)
        self.assertEqual(advisory.execution, "DESATIVADA")
        self.assertIn(
            advisory.suggestion,
            ("SUGESTAO_COMPRA", "SUGESTAO_VENDA", "SEM_SUGESTAO"),
        )

        # aprendizado com resultado observado
        evidence_id = advisor.record_outcome(
            advisory, outcome_score=0.9, signal="ma_cross"
        )
        self.assertEqual(learner.learn_from_ledger(ledger), 1)
        self.assertIn("ma_cross", learner.weights())
        self.assertGreaterEqual(memory.count(), 1)

        # registry de modelos do Brain
        registry = ModelRegistry(brain_db)
        card = registry.register(
            "advisor_v1", "rules",
            {"base": "ma_cross+rsi"},
            description="regras deterministicas do advisor",
        )
        registry.promote(card.name)
        self.assertEqual(
            registry.get("advisor_v1").status, "ACTIVE"
        )

        # ---------------- GUARDRAIL ----------------
        brain_dir = Path(investai_brain.__file__).resolve().parent
        audit_result = audit_package(brain_dir)
        self.assertEqual(audit_result["violations"], [])

    def test_brain_isolated_from_risk_surface(self):
        """O Advisory nao expoe nenhum metodo de execucao/risco."""
        brain_db = Database(self.root / "brain.db")
        advisor = MarketAdvisor(
            knowledge=KnowledgeBase(brain_db),
            ledger=EvidenceLedger(brain_db),
            learner=OutcomeLearner(brain_db),
            memory=EpisodicMemory(brain_db),
        )
        advisory = advisor.advise("ETHUSDT")
        self.assertFalse(hasattr(advisory, "authorize"))
        self.assertFalse(hasattr(advisory, "open_position"))
        self.assertEqual(advisory.execution, "DESATIVADA")
        self.assertTrue(advisory.disclaimers)

    def test_risk_audit_and_brain_ledger_are_separate(self):
        """Auditoria de risco e evidencia do Brain usam bancos distintos."""
        risk_audit = RiskAuditLog(Database(self.root / "a1.db"))
        brain_ledger = EvidenceLedger(Database(self.root / "a2.db"))
        risk_audit.record("OPEN", {"asset": "BTCUSDT"})
        brain_ledger.record("tese", "pesquisa", 0.7)

        self.assertEqual(risk_audit.count(), 1)
        self.assertEqual(len(brain_ledger.list()), 1)
        # bancos fisicamente separados
        self.assertTrue((self.root / "a1.db").exists())
        self.assertTrue((self.root / "a2.db").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
