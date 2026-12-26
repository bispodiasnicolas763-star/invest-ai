import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from investai_core.monitoring import HealthRegistry, HealthResult
from investai_core.storage import Database
from investai_observability import (
    AlertEngine, MonitorFinding, MonitorResult, MonitorStatus,
    ObservabilityService, ObservabilityStore, SelfDiagnostic, Severity,
)


NOW = datetime(2026, 12, 25, tzinfo=timezone.utc).isoformat()


class TestAlertsAndDiagnostics(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ObservabilityStore(Database(Path(self.tmp.name) / "obs.db"))

    def tearDown(self):
        self.tmp.cleanup()

    def result(self, component="DATA", findings=()):
        return MonitorResult(
            component, MonitorStatus.WARNING if findings else MonitorStatus.OK,
            NOW, "monitor test", {"sample_count": 3}, tuple(findings),
        )

    def test_alert_engine_opens_refreshes_and_resolves(self):
        engine = AlertEngine(self.store)
        finding = MonitorFinding(
            "DATA_STALE", Severity.CRITICAL, "Data stale", "Feed stale",
            {"age": 100}, "DATA_STALE:BTC",
        )
        first = engine.process(self.result(findings=(finding,)))
        self.assertEqual(first["raised_or_refreshed"], 1)
        second = engine.process(self.result(findings=(finding,)))
        self.assertEqual(second["raised_or_refreshed"], 1)
        self.assertEqual(self.store.list_alerts()[0]["occurrences"], 2)
        cleared = engine.process(self.result())
        self.assertEqual(cleared["resolved"], ["DATA_STALE:BTC"])
        self.assertEqual(self.store.list_alerts(), [])

    def test_unknown_monitor_result_does_not_resolve_existing_alert(self):
        engine = AlertEngine(self.store)
        finding = MonitorFinding("MODEL_DRIFT", Severity.CRITICAL, "drift", "drift", {}, "MODEL:drift")
        engine.process(self.result("MODEL", (finding,)))
        unknown = MonitorResult("MODEL", MonitorStatus.UNKNOWN, NOW, "not enough samples", {}, ())
        output = engine.process(unknown)
        self.assertEqual(output["resolved"], [])
        self.assertEqual(self.store.list_alerts()[0]["status"], "OPEN")

    def test_monitor_never_resolves_another_component_alert(self):
        engine = AlertEngine(self.store)
        data_finding = MonitorFinding("DATA_STALE", Severity.CRITICAL, "stale", "stale", {}, "DATA:stale")
        risk_finding = MonitorFinding("RISK_NOT_ASSESSED", Severity.CRITICAL, "risk", "risk", {}, "RISK:not_assessed")
        engine.process(self.result("DATA", (data_finding,)))
        engine.process(self.result("RISK", (risk_finding,)))
        engine.process(self.result("DATA", ()))
        active = {item["alert_key"] for item in self.store.list_alerts()}
        self.assertEqual(active, {"RISK:not_assessed"})

    def test_acknowledge_requires_actor(self):
        engine = AlertEngine(self.store)
        finding = MonitorFinding("X", Severity.WARNING, "x", "x")
        engine.process(self.result(findings=(finding,)))
        with self.assertRaises(ValueError):
            engine.acknowledge("DATA:X", actor="")
        self.assertTrue(engine.acknowledge("DATA:X", actor="operator"))

    def test_self_diagnostic_reports_healthy_database_and_chain(self):
        self.store.record_event("CORE", "BOOT")
        report = SelfDiagnostic(self.store).run()
        self.assertEqual(report.status, MonitorStatus.OK)
        self.assertTrue(all(item["ok"] for item in report.checks))

    def test_self_diagnostic_fails_on_tampered_chain(self):
        self.store.record_event("CORE", "BOOT")
        import sqlite3
        con = sqlite3.connect(self.store.db.path)
        try:
            con.execute("DROP TRIGGER trg_obs_events_no_update")
            con.execute("UPDATE obs_events SET event_type='ALTERED' WHERE seq=1")
            con.commit()
        finally:
            con.close()
        report = SelfDiagnostic(self.store).run()
        self.assertEqual(report.status, MonitorStatus.CRITICAL)
        self.assertTrue(any(item["name"] == "event_chain" and not item["ok"] for item in report.checks))
        self.assertTrue(any("Isole uma copia" in item for item in report.recommendations))

    def test_custom_health_check_cannot_shadow_builtin_security_check(self):
        registry = HealthRegistry()
        registry.register("event_chain", lambda: HealthResult("event_chain", True, "spoofed"))
        with self.assertRaises(ValueError):
            SelfDiagnostic(self.store, registry=registry)

    def test_custom_health_check_isolated(self):
        registry = HealthRegistry()
        registry.register("external_dependency", lambda: HealthResult("external_dependency", False, "offline"))
        report = SelfDiagnostic(self.store, registry=registry).run()
        self.assertEqual(report.status, MonitorStatus.CRITICAL)
        self.assertTrue(any(item["name"] == "external_dependency" for item in report.checks))

    def test_observability_service_records_result_event_metrics_and_alert(self):
        service = ObservabilityService(self.store)
        finding = MonitorFinding("DATA_STALE", Severity.CRITICAL, "stale", "feed stale")
        result = self.result(findings=(finding,))
        output = service.observe(result)
        self.assertEqual(output["event"]["event_type"], "MONITOR_EVALUATED")
        self.assertEqual(output["metrics_recorded"], 1)
        self.assertEqual(len(self.store.list_alerts()), 1)
        self.assertEqual(self.store.verify_event_chain(), (True, []))


if __name__ == "__main__":
    unittest.main()
