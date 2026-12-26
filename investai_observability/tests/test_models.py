import unittest
from datetime import datetime, timezone

from investai_observability.models import (
    DiagnosticReport, MonitorFinding, MonitorResult, MonitorStatus, Severity, utc_now,
)


STAMP = datetime(2026, 12, 25, tzinfo=timezone.utc).isoformat()


class TestObservabilityModels(unittest.TestCase):
    def test_finding_validation_and_serialization(self):
        finding = MonitorFinding("DATA_STALE", Severity.WARNING, "Stale", "Delayed", {"age": 9}, "DATA:BTC")
        self.assertEqual(finding.to_dict()["severity"], "WARNING")
        self.assertEqual(finding.to_dict()["details"], {"age": 9})
        cases = (
            {"code": " "}, {"severity": "WARNING"}, {"title": ""},
            {"message": 3}, {"details": []}, {"dedupe_key": " "},
        )
        for override in cases:
            values = {"code": "X", "severity": Severity.INFO, "title": "X", "message": "m", "details": {}, "dedupe_key": None}
            values.update(override)
            with self.subTest(override=override), self.assertRaises(ValueError):
                MonitorFinding(**values)

    def test_monitor_result_validation_and_serialization(self):
        finding = MonitorFinding("X", Severity.INFO, "x", "y")
        result = MonitorResult("DATA", MonitorStatus.OK, STAMP, "done", {"n": 2}, (finding,))
        serialized = result.to_dict()
        self.assertEqual(serialized["status"], "OK")
        self.assertEqual(serialized["findings"][0]["code"], "X")
        cases = (
            {"component": " "}, {"status": "OK"}, {"checked_at": ""},
            {"summary": 1}, {"metrics": []}, {"findings": (object(),)},
        )
        for override in cases:
            values = {"component": "DATA", "status": MonitorStatus.OK, "checked_at": STAMP,
                      "summary": "ok", "metrics": {}, "findings": ()}
            values.update(override)
            with self.subTest(override=override), self.assertRaises(ValueError):
                MonitorResult(**values)

    def test_diagnostic_report_serialization_and_utc_clock(self):
        report = DiagnosticReport(STAMP, MonitorStatus.WARNING, ({"name": "db", "ok": False},), ("inspect",))
        self.assertEqual(report.to_dict(), {
            "checked_at": STAMP, "status": "WARNING", "checks": [{"name": "db", "ok": False}],
            "recommendations": ["inspect"],
        })
        self.assertEqual(utc_now().utcoffset().total_seconds(), 0)


if __name__ == "__main__":
    unittest.main()
