import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path

from investai_core.storage import Database
from investai_observability import ObservabilityStore


class TestObservabilityStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "observability.db")
        self.store = ObservabilityStore(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_event_chain_and_idempotency(self):
        first = self.store.record_event(
            "DATA", "FETCH_OK", payload={"count": 4}, event_id="fetch-1",
            occurred_at=datetime(2026, 12, 25, tzinfo=timezone.utc),
        )
        duplicate = self.store.record_event(
            "DATA", "FETCH_OK", payload={"count": 4}, event_id="fetch-1",
            occurred_at=datetime(2026, 12, 26, tzinfo=timezone.utc),
        )
        self.assertEqual(first["seq"], 1)
        self.assertTrue(duplicate["duplicate"])
        with self.assertRaises(ValueError):
            self.store.record_event("DATA", "FETCH_OK", payload={"count": 5}, event_id="fetch-1")
        self.assertEqual(self.store.verify_event_chain(), (True, []))
        self.assertEqual(len(self.store.list_events()), 1)

    def test_event_ledger_blocks_update_and_delete(self):
        self.store.record_event("CORE", "STARTED")
        import sqlite3
        con = sqlite3.connect(self.db.path)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("UPDATE obs_events SET severity='CRITICAL' WHERE seq=1")
            con.rollback()
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("DELETE FROM obs_events WHERE seq=1")
        finally:
            con.close()

    def test_hash_chain_detects_manual_tampering(self):
        self.store.record_event("CORE", "STARTED", payload={"state": "ok"})
        import sqlite3
        con = sqlite3.connect(self.db.path)
        try:
            con.execute("DROP TRIGGER trg_obs_events_no_update")
            con.execute("UPDATE obs_events SET payload=? WHERE seq=1", ('{"state":"changed"}',))
            con.commit()
        finally:
            con.close()
        ok, problems = self.store.verify_event_chain()
        self.assertFalse(ok)
        self.assertTrue(any("hash invalido" in item for item in problems))

    def test_concurrent_append_serializes_sequence(self):
        failures = []
        def write(worker):
            try:
                for index in range(15):
                    self.store.record_event(
                        "CONCURRENCY", "WRITE", payload={"worker": worker, "index": index}
                    )
            except Exception as exc:  # pragma: no cover - failure path asserted below
                failures.append(exc)
        threads = [threading.Thread(target=write, args=(i,)) for i in range(6)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(failures, [])
        events = self.store.list_events(limit=1000)
        self.assertEqual(len(events), 90)
        self.assertEqual([item["seq"] for item in events], list(range(1, 91)))
        self.assertEqual(self.store.verify_event_chain(), (True, []))

    def test_metric_ledger_blocks_mutation(self):
        self.store.record_metric("CORE.latency", 1.5, source="CORE")
        import sqlite3
        con = sqlite3.connect(self.db.path)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("UPDATE obs_metrics SET value=99 WHERE name='CORE.latency'")
            con.rollback()
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("DELETE FROM obs_metrics WHERE name='CORE.latency'")
        finally:
            con.close()

    def test_metric_validation_query_and_idempotency(self):
        stamp = datetime(2026, 12, 25, tzinfo=timezone.utc)
        self.store.record_metric("DATA.age_seconds", 12.5, source="DATA", labels={"symbol": "BTC"}, metric_id="m1", recorded_at=stamp)
        duplicate = self.store.record_metric("DATA.age_seconds", 12.5, source="DATA", labels={"symbol": "BTC"}, metric_id="m1", recorded_at=datetime(2026, 12, 26, tzinfo=timezone.utc))
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(self.store.query_metrics("DATA.age_seconds")[0]["value"], 12.5)
        for value in (True, float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.store.record_metric("invalid", value, source="DATA")

    def test_alert_state_transitions_are_audited(self):
        alert = self.store.set_alert(
            alert_key="DATA:STALE:BTC", component="DATA", code="DATA_STALE",
            severity="CRITICAL", title="Dados atrasados", message="Sem candles recentes.",
            details={"age": 100},
        )
        self.assertEqual(alert["status"], "OPEN")
        refreshed = self.store.set_alert(
            alert_key="DATA:STALE:BTC", component="DATA", code="DATA_STALE",
            severity="CRITICAL", title="Dados atrasados", message="Ainda atrasado.",
            details={"age": 120},
        )
        self.assertEqual(refreshed["occurrences"], 2)
        self.assertTrue(self.store.acknowledge_alert("DATA:STALE:BTC", actor="operator"))
        self.assertEqual(self.store.list_alerts()[0]["status"], "ACKNOWLEDGED")
        self.assertTrue(self.store.resolve_alert("DATA:STALE:BTC"))
        self.assertEqual(self.store.list_alerts(), [])
        self.assertEqual(self.store.list_alerts(include_resolved=True)[0]["status"], "RESOLVED")
        self.assertEqual(self.store.verify_event_chain(), (True, []))

    def test_alert_update_rolls_back_if_audit_append_fails(self):
        original = self.store._append_event_tx
        def fail(*args, **kwargs):
            raise RuntimeError("forced audit error")
        self.store._append_event_tx = fail
        try:
            with self.assertRaises(RuntimeError):
                self.store.set_alert(
                    alert_key="RISK:BLOCK", component="RISK", code="BLOCK",
                    severity="WARNING", title="Blocked", message="Blocked",
                    details={},
                )
        finally:
            self.store._append_event_tx = original
        self.assertEqual(self.store.list_alerts(include_resolved=True), [])
        self.assertEqual(self.store.list_events(), [])

    def test_invalid_event_inputs_rejected(self):
        for args in (
            ("../CORE", "START"), ("CORE", "bad event name"),
            ("CORE", "START"),
        ):
            if args == ("CORE", "START"):
                with self.assertRaises(ValueError):
                    self.store.record_event(*args, payload={"n": float("nan")})
            else:
                with self.assertRaises(ValueError):
                    self.store.record_event(*args)


if __name__ == "__main__":
    unittest.main()
