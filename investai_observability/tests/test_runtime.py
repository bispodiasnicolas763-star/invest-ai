import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from investai_core.contracts import Bar
from investai_core.storage import Database
from investai_observability import (
    MonitorStatus, MonitoringRuntime, ObservabilityService,
    ObservabilityStore,
)


NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)


class TestMonitoringRuntime(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        store = ObservabilityStore(Database(Path(self.tmp.name) / "obs.db"))
        self.service = ObservabilityService(store)
        self.runtime = MonitoringRuntime(self.service)

    def tearDown(self):
        self.tmp.cleanup()

    def test_runtime_executes_persists_and_alerts_data_monitor(self):
        bars = [Bar("BTCUSDT", "1h", NOW - timedelta(hours=5-i),
                    100, 102, 99, 101, 10) for i in range(5)]
        output = self.runtime.evaluate_data(bars, timeframe="1h", now=NOW)
        self.assertEqual(output["result"].status, MonitorStatus.WARNING if output["result"].findings else MonitorStatus.OK)
        self.assertEqual(output["persistence"]["event"]["event_type"], "MONITOR_EVALUATED")
        self.assertIsNotNone(self.runtime.self_diagnostic())

    def test_runtime_risk_monitor_persists_critical_alert(self):
        output = self.runtime.evaluate_risk([{"status": "NOT_ASSESSED", "reason_code": "unavailable"}], now=NOW)
        self.assertEqual(output["result"].status, MonitorStatus.CRITICAL)
        alerts = self.service.store.list_alerts()
        self.assertTrue(any(item["code"] == "RISK_NOT_ASSESSED" for item in alerts))

    def test_runtime_model_monitor_persists_metric(self):
        predictions = [0.01] * 40
        realized = [0.01] * 20 + [-0.10, -0.10] * 10
        output = self.runtime.evaluate_model_predictions(predictions, realized, now=NOW)
        self.assertEqual(output["result"].status, MonitorStatus.CRITICAL)
        self.assertTrue(self.service.store.query_metrics("MODEL.recent_mae"))

    def test_runtime_does_not_spawn_or_retain_background_threads(self):
        import threading
        before = {thread.ident for thread in threading.enumerate()}
        self.runtime.self_diagnostic()
        after = {thread.ident for thread in threading.enumerate()}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
