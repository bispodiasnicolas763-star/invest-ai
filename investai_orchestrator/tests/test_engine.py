"""Testes da orquestracao modular ponta a ponta e isolamento de falhas."""

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from investai_brain import (
    EvidenceLedger, EpisodicMemory, KnowledgeBase, MarketAdvisor,
    OutcomeLearner, RAGPipeline,
)
from investai_core.storage import Database
from investai_data import DataService, default_registry
from investai_orchestrator import AnalysisOrchestrator
from investai_quant import MovingAverageCross, RsiReversion

END = datetime(2026, 12, 1, tzinfo=timezone.utc)


class FailingDataService:
    def fetch(self, source, symbol, timeframe, **kwargs):
        if symbol == "ETHUSDT":
            raise RuntimeError("provider indisponivel para ETH")
        return DataService(default_registry()).fetch(
            "synthetic", symbol, timeframe, **kwargs
        )


class TestAnalysisOrchestrator(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db = Database(Path(self.tmp.name) / "brain.db")
        self.kb = KnowledgeBase(db)
        self.kb.add_document(
            "Premissas multiativo", "docs/architecture.md",
            "O Risk Gate e obrigatorio para qualquer abertura simulada. "
            "O backtest quantitativo usa dados historicos validados.",
            metadata={"source_type": "PROJECT_DOC", "trust_tier": "HIGH"},
        )
        self.rag = RAGPipeline(self.kb)
        self.advisor = MarketAdvisor(
            knowledge=self.kb,
            ledger=EvidenceLedger(db),
            learner=OutcomeLearner(db),
            memory=EpisodicMemory(db),
            rag=self.rag,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_chain_data_quant_brain_without_execution(self):
        orchestrator = AnalysisOrchestrator(
            DataService(default_registry()),
            [MovingAverageCross(5, 20), RsiReversion(14)],
            advisor=self.advisor,
            rag=self.rag,
        )
        report = orchestrator.run(
            ["BTCUSDT", "ETHUSDT"], source="synthetic",
            timeframe="1h", limit=100, end_time=END,
        )
        payload = report.to_dict()
        self.assertEqual(len(payload["assets"]), 2)
        for asset in payload["assets"]:
            self.assertEqual(asset["status"], "OK")
            self.assertEqual(asset["bar_count"], 100)
            self.assertEqual(len(asset["signals"]), 2)
            self.assertEqual(len(asset["backtests"]), 2)
            self.assertIsNotNone(asset["knowledge"])
            self.assertIsNotNone(asset["advisory"])
            self.assertEqual(asset["risk_status"], "NOT_ASSESSED")
            self.assertEqual(asset["execution"], "DISABLED")
        self.assertEqual(payload["execution"], "DISABLED")
        self.assertFalse(payload["financial_orders_sent"])
        self.assertEqual(payload["risk_assessment"], "NOT_PERFORMED_BY_ANALYTIC_ORCHESTRATOR")
        self.assertTrue(any(event["stage"] == "BRAIN:ADVISOR" for event in payload["events"]))

    def test_asset_failure_is_isolated(self):
        orchestrator = AnalysisOrchestrator(
            FailingDataService(), [MovingAverageCross(5, 20)]
        )
        report = orchestrator.run(
            ["BTCUSDT", "ETHUSDT"], source="synthetic",
            timeframe="1h", limit=80, end_time=END,
        )
        assets = {item.asset: item for item in report.assets}
        self.assertEqual(assets["BTCUSDT"].status, "OK")
        self.assertEqual(assets["ETHUSDT"].status, "FAILED")
        self.assertEqual(len(report.errors), 1)
        self.assertEqual(report.errors[0]["asset"], "ETHUSDT")

    def test_validation_rejects_duplicate_and_invalid_symbols(self):
        orchestrator = AnalysisOrchestrator(
            DataService(default_registry()), [MovingAverageCross(5, 20)]
        )
        for symbols in (["BTCUSDT", "btcusdt"], ["../secret"], [], ["X" * 129]):
            with self.subTest(symbols=symbols), self.assertRaises(ValueError):
                orchestrator.run(symbols, source="synthetic", timeframe="1h")

    def test_minimum_bars_is_enforced_and_report_is_partial(self):
        orchestrator = AnalysisOrchestrator(
            DataService(default_registry()), [MovingAverageCross(5, 20)]
        )
        report = orchestrator.run(
            ["BTCUSDT"], source="synthetic", timeframe="1h",
            limit=10, end_time=END,
        )
        self.assertEqual(report.assets[0].status, "FAILED")
        self.assertIn("Barras insuficientes", report.assets[0].errors[0]["message"])

    def test_orchestrator_source_has_no_execution_imports(self):
        from pathlib import Path
        import investai_orchestrator
        import ast
        source = (Path(investai_orchestrator.__file__).parent / "engine.py").read_text()
        tree = ast.parse(source)
        imported = []
        called = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.append(node.module or "")
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                called.append(node.func.attr)
        self.assertFalse(any("simulation" in name or "broker" in name for name in imported))
        self.assertNotIn("open_position", called)


    def test_constructor_rejects_invalid_components(self):
        with self.assertRaises(ValueError):
            AnalysisOrchestrator(DataService(default_registry()), [])
        with self.assertRaises(TypeError):
            AnalysisOrchestrator(DataService(default_registry()), [object()])
        with self.assertRaises(ValueError):
            AnalysisOrchestrator(DataService(default_registry()), [MovingAverageCross(5, 20)], minimum_bars=True)
        with self.assertRaises(TypeError):
            AnalysisOrchestrator(object(), [MovingAverageCross(5, 20)])
        with self.assertRaises(TypeError):
            AnalysisOrchestrator(DataService(default_registry()), [MovingAverageCross(5, 20)], rag=object())
        with self.assertRaises(TypeError):
            AnalysisOrchestrator(DataService(default_registry()), [MovingAverageCross(5, 20)], advisor=object())
        with self.assertRaises(ValueError):
            AnalysisOrchestrator(DataService(default_registry()), [MovingAverageCross(5, 20), MovingAverageCross(5, 20)])

    def test_run_rejects_invalid_parameters(self):
        orchestrator = AnalysisOrchestrator(
            DataService(default_registry()), [MovingAverageCross(5, 20)]
        )
        invalid_calls = [
            {"symbols": ["BTCUSDT"], "source": "", "timeframe": "1h"},
            {"symbols": ["BTCUSDT"], "source": "synthetic", "timeframe": ""},
            {"symbols": ["BTCUSDT"], "source": "synthetic", "timeframe": "1h", "limit": True},
            {"symbols": ["BTCUSDT"], "source": "synthetic", "timeframe": "1h", "limit": 5001},
            {"symbols": ["BTCUSDT"], "source": "synthetic", "timeframe": "1h", "end_time": datetime(2026, 1, 1)},
        ]
        for call in invalid_calls:
            with self.subTest(call=call), self.assertRaises(ValueError):
                symbols = call.pop("symbols")
                orchestrator.run(symbols, **call)

    def test_strategy_and_brain_failures_are_isolated(self):
        from types import SimpleNamespace
        from investai_quant.strategies import Strategy, Signal

        class FailingStrategy(Strategy):
            name = "failing_strategy"
            min_bars = 2
            def evaluate(self, bars, index=None):
                raise RuntimeError("strategy failed")

        class FailingRag:
            def answer(self, query, top_k=3):
                raise RuntimeError("rag failed")

        class FailingAdvisor:
            def advise(self, symbol, indicators=None, question=None):
                raise RuntimeError("advisor failed")

        orchestrator = AnalysisOrchestrator(
            DataService(default_registry()),
            [MovingAverageCross(5, 20), FailingStrategy()],
            rag=FailingRag(), advisor=FailingAdvisor(),
        )
        report = orchestrator.run(
            ["BTCUSDT"], source="synthetic", timeframe="1h",
            limit=80, end_time=END,
        )
        asset = report.assets[0]
        self.assertEqual(asset.status, "PARTIAL")
        self.assertEqual(len(asset.signals), 1)
        self.assertEqual(len(asset.errors), 3)
        self.assertIsNone(asset.knowledge)
        self.assertIsNone(asset.advisory)
        self.assertTrue(any(
            event.stage == "RISK:ma_cross" and event.status == "NOT_ASSESSED"
            for event in report.events
        ))
        self.assertEqual(asset.risk_status, "NOT_ASSESSED")
        self.assertFalse(any(
            item.get("authorization_issued", False) for item in asset.risk_assessments
        ))

    def test_provider_contract_mismatch_is_rejected(self):
        from types import SimpleNamespace
        from investai_core.contracts import Bar
        from datetime import timedelta

        first = Bar(
            symbol="BTCUSDT", timeframe="1h", open_time=END - timedelta(hours=2),
            open=100, high=101, low=99, close=100, volume=10,
        )
        second = Bar(
            symbol="BTCUSDT", timeframe="1h", open_time=END - timedelta(hours=1),
            open=100, high=102, low=99, close=101, volume=10,
        )

        class StaticService:
            def __init__(self, bars):
                self.bars = bars
            def fetch(self, *args, **kwargs):
                return SimpleNamespace(bars=self.bars, source="fake", stats={})

        for bars in ([object()] * 20, [first] * 20, [second, first] + [first] * 18):
            orchestrator = AnalysisOrchestrator(
                StaticService(bars), [MovingAverageCross(5, 20)], minimum_bars=2
            )
            report = orchestrator.run(["BTCUSDT"], source="fake", timeframe="1h")
            self.assertEqual(report.assets[0].status, "FAILED")
            self.assertIn("provider retornou", report.assets[0].errors[0]["message"])

    def test_provider_symbol_and_timeframe_mismatch(self):
        from types import SimpleNamespace
        from datetime import timedelta
        from investai_core.contracts import Bar

        base_time = END - timedelta(hours=20)
        def make_bar(symbol, timeframe, index):
            return Bar(
                symbol=symbol, timeframe=timeframe,
                open_time=base_time + timedelta(hours=index),
                open=100, high=102, low=99, close=101, volume=10,
            )

        class StaticService:
            def __init__(self, bars): self.bars = bars
            def fetch(self, *args, **kwargs):
                return SimpleNamespace(bars=self.bars, source="fake", stats={})

        cases = [
            [make_bar("ETHUSDT", "1h", i) for i in range(25)],
            [make_bar("BTCUSDT", "5m", i) for i in range(25)],
        ]
        for bars in cases:
            orchestrator = AnalysisOrchestrator(
                StaticService(bars), [MovingAverageCross(5, 20)], minimum_bars=2
            )
            report = orchestrator.run(["BTCUSDT"], source="fake", timeframe="1h")
            self.assertEqual(report.assets[0].status, "FAILED")
            self.assertIn("divergente", report.assets[0].errors[0]["message"])

    def test_brain_adapter_fallbacks_and_no_evidence(self):
        from types import SimpleNamespace
        class SimpleRag:
            def answer(self, query, top_k=3):
                return SimpleNamespace(answer="SEM_EVIDENCIA", grounded=False)
        class SimpleAdvisor:
            def advise(self, symbol, indicators=None, question=None):
                return SimpleNamespace(suggestion="SEM_SUGESTAO")
        orchestrator = AnalysisOrchestrator(
            DataService(default_registry()), [MovingAverageCross(5, 20)],
            rag=SimpleRag(), advisor=SimpleAdvisor(),
        )
        report = orchestrator.run(
            ["BTCUSDT"], source="synthetic", timeframe="1h",
            limit=80, end_time=END,
        )
        asset = report.assets[0]
        self.assertFalse(asset.knowledge["grounded"])
        self.assertEqual(asset.advisory["suggestion"], "SEM_SUGESTAO")
        self.assertEqual(asset.advisory["execution"], "DESATIVADA")

    def test_symbols_limits_and_error_message_truncation(self):
        from types import SimpleNamespace
        orchestrator = AnalysisOrchestrator(
            DataService(default_registry()), [MovingAverageCross(5, 20)]
        )
        for symbols in ([1], [""], ["BTCUSDT"] * 101):
            with self.subTest(symbols=str(symbols)[:30]), self.assertRaises(ValueError):
                orchestrator.run(symbols, source="synthetic", timeframe="1h")
        error = orchestrator._error("TEST", RuntimeError("x" * 1000))
        self.assertEqual(len(error["message"]), 500)

    def test_unexpected_asset_pipeline_error_is_recorded(self):
        orchestrator = AnalysisOrchestrator(
            DataService(default_registry()), [MovingAverageCross(5, 20)]
        )
        def fail_asset(*args, **kwargs):
            raise RuntimeError("unexpected orchestration failure")
        orchestrator._analyze_asset = fail_asset
        report = orchestrator.run(
            ["BTCUSDT"], source="synthetic", timeframe="1h"
        )
        self.assertEqual(len(report.errors), 1)
        self.assertEqual(report.errors[0]["stage"], "ASSET_PIPELINE")
        self.assertEqual(report.events[-1].status, "PARTIAL")


if __name__ == "__main__":
    unittest.main(verbosity=2)
