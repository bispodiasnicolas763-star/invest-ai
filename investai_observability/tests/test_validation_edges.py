import math
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from investai_core.errors import StorageError
from investai_core.storage import Database
from investai_observability import ObservabilityStore
from investai_observability.store import _canonical, _timestamp


class TestObservabilityValidationEdges(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "obs.db"
        self.store = ObservabilityStore(Database(self.path))

    def tearDown(self):
        self.tmp.cleanup()

    def test_wrong_database_and_incompatible_schema_are_rejected(self):
        with self.assertRaises(TypeError):
            ObservabilityStore(object())
        with self.store.db.connect() as con:
            con.execute("UPDATE obs_metadata SET value='999' WHERE key='schema_version'")
        with self.assertRaises(StorageError):
            ObservabilityStore(Database(self.path))

    def test_timestamp_and_json_reject_malformed_inputs(self):
        for value in ("not-a-date", datetime(2026, 1, 1), object()):
            with self.subTest(value=value), self.assertRaises(ValueError):
                _timestamp(value)
        for value in (object(), float("nan"), {"cycle": None}):
            with self.subTest(value=value):
                if isinstance(value, dict):
                    value["cycle"] = value
                with self.assertRaises(ValueError):
                    _canonical(value)

    def test_event_validation_rejects_bad_optional_fields(self):
        cases = (
            {"severity": "DEBUG"}, {"payload": []}, {"correlation_id": 10},
            {"correlation_id": "x" * 129}, {"event_id": ""},
            {"event_id": "x" * 129},
        )
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.store.record_event("CORE", "EVENT", **kwargs)
        with self.assertRaises(ValueError):
            self.store.record_event("CORE", "EVENT", occurred_at="2026-01-01T00:00:00")
        with self.assertRaises(ValueError):
            self.store.record_event("CORE", "EVENT", payload={"x": "x" * 1_000_001})
        with self.assertRaises(ValueError):
            self.store.record_event("CORE", "EVENT", severity=[])

    def test_metric_validation_rejects_labels_and_duplicate_conflict(self):
        cases = (
            {"name": "bad name", "value": 1, "source": "DATA"},
            {"name": "ok", "value": 1, "source": "bad source"},
            {"name": "ok", "value": 1, "source": "DATA", "unit": "x" * 33},
            {"name": "ok", "value": 1, "source": "DATA", "labels": {1: "x"}},
            {"name": "ok", "value": 1, "source": "DATA", "labels": {"x": "x" * 5000}},
            {"name": "ok", "value": 1, "source": "DATA", "labels": {str(i): i for i in range(21)}},
        )
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.store.record_metric(**kwargs)
        self.store.record_metric("DATA.value", 1.0, source="DATA", metric_id="same")
        with self.assertRaises(ValueError):
            self.store.record_metric("DATA.value", 2.0, source="DATA", metric_id="same")
        with self.assertRaises(ValueError):
            self.store.record_metric("DATA.value", 1.0, source="DATA", labels={"x": "y"}, metric_id="same")
        with self.assertRaises(ValueError):
            self.store.record_metric("DATA.value", 10 ** 10000, source="DATA")
        with self.assertRaises(ValueError):
            self.store.record_metric("DATA.value", 1.0, source="DATA", metric_id=[])

    def test_metric_query_and_event_list_limits(self):
        for method in (self.store.list_events, self.store.list_alerts):
            with self.assertRaises(ValueError):
                method(limit=0)
            with self.assertRaises(ValueError):
                method(limit=True)
        with self.assertRaises(ValueError):
            self.store.query_metrics("")
        with self.assertRaises(ValueError):
            self.store.query_metrics("x", limit=0)
        with self.assertRaises(ValueError):
            self.store.query_metrics("x", since="invalid")
        with self.assertRaises(ValueError):
            self.store.list_alerts(include_resolved=1)

    def test_alert_missing_resolved_and_invalid_arguments(self):
        self.assertFalse(self.store.resolve_alert("absent"))
        self.assertFalse(self.store.acknowledge_alert("absent", actor="operator"))
        with self.assertRaises(ValueError):
            self.store.acknowledge_alert("absent", actor=" " )
        with self.assertRaises(ValueError):
            self.store.resolve_alert([], reason="invalid")
        with self.assertRaises(ValueError):
            self.store.acknowledge_alert([], actor="operator")
        self.store.set_alert(alert_key="DATA:X", component="DATA", code="X", severity="WARNING",
                             title="warning", message="message", details={})
        self.assertTrue(self.store.resolve_alert("DATA:X"))
        self.assertFalse(self.store.resolve_alert("DATA:X"))
        self.assertFalse(self.store.acknowledge_alert("DATA:X", actor="operator"))
        cases = (
            {"alert_key": "", "component": "DATA", "code": "X", "severity": "WARNING", "title": "t", "message": "m", "details": {}},
            {"alert_key": "DATA:X", "component": "bad component", "code": "X", "severity": "WARNING", "title": "t", "message": "m", "details": {}},
            {"alert_key": "DATA:X", "component": "DATA", "code": "X", "severity": "DEBUG", "title": "t", "message": "m", "details": {}},
            {"alert_key": "DATA:X", "component": "DATA", "code": "X", "severity": "WARNING", "title": "t", "message": "m", "details": []},
        )
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.store.set_alert(**kwargs)


if __name__ == "__main__":
    unittest.main()
