import tempfile
import unittest
from pathlib import Path

from investai_core.storage import Database
from investai_data import DataService, default_registry
from investai_observability import ObservabilityService, ObservabilityStore
from investai_orchestrator import AnalysisOrchestrator
from investai_quant import MovingAverageCross


class FailingTelemetry:
    def record_event(self, *args, **kwargs):
        raise OSError("telemetry unavailable")


class TestOrchestratorObservability(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ObservabilityStore(Database(Path(self.tmp.name) / "obs.db"))

    def tearDown(self):
        self.tmp.cleanup()

    def make_report(self, telemetry):
        orchestrator = AnalysisOrchestrator(
            DataService(default_registry()), [MovingAverageCross(5, 20)],
            observability=telemetry,
        )
        return orchestrator.run(
            ["BTCUSDT"], source="synthetic", timeframe="1h", limit=80,
        )

    def test_orchestrator_events_are_persisted_with_run_correlation(self):
        report = self.make_report(ObservabilityService(self.store))
        events = self.store.list_events(component="ORCHESTRATOR", limit=1000)
        self.assertGreaterEqual(len(events), len(report.events))
        self.assertTrue(all(item["correlation_id"] == report.run_id for item in events))
        self.assertEqual(report.telemetry_errors, ())
        self.assertEqual(self.store.verify_event_chain(), (True, []))

    def test_telemetry_failure_does_not_break_analysis_and_is_reported(self):
        report = self.make_report(FailingTelemetry())
        self.assertEqual(report.assets[0].status, "OK")
        self.assertTrue(report.telemetry_errors)
        self.assertTrue(all(item["type"] == "OSError" for item in report.telemetry_errors))

    def test_invalid_telemetry_adapter_rejected(self):
        with self.assertRaises(TypeError):
            AnalysisOrchestrator(DataService(default_registry()), [MovingAverageCross(5, 20)], observability=object())


if __name__ == "__main__":
    unittest.main()
