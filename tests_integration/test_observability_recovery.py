"""Persistencia apos reinicio e concorrencia na camada de observabilidade."""

import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from investai_core.storage import Database
from investai_observability import ObservabilityStore


class TestObservabilityRecovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "observability.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_committed_events_and_alerts_survive_process_crash(self):
        code = r'''\
import os, sys
from investai_core.storage import Database
from investai_observability import ObservabilityStore
store = ObservabilityStore(Database(sys.argv[1]))
store.record_event("CORE", "BOOT", payload={"pid": os.getpid()})
store.set_alert(alert_key="DATA:STALE", component="DATA", code="DATA_STALE",
    severity="CRITICAL", title="Stale", message="Feed stale", details={"age": 100})
os._exit(23)
'''
        result = subprocess.run(
            [sys.executable, "-c", code, str(self.db_path)],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 23, result.stderr)
        store = ObservabilityStore(Database(self.db_path))
        self.assertEqual(len(store.list_events()), 2)
        self.assertEqual(store.list_alerts()[0]["status"], "OPEN")
        self.assertEqual(store.verify_event_chain(), (True, []))
        self.assertTrue(store.health_check()["ok"])

    def test_concurrent_alert_refresh_is_serialized(self):
        store = ObservabilityStore(Database(self.db_path))
        errors = []
        def update(index):
            try:
                store.set_alert(
                    alert_key="RISK:BLOCKED:BTC", component="RISK",
                    code="RISK_BLOCKED", severity="WARNING",
                    title="Blocked", message="Portfolio policy blocked signal",
                    details={"worker": index},
                )
            except Exception as exc:  # pragma: no cover - asserted below
                errors.append(exc)
        workers = [threading.Thread(target=update, args=(index,)) for index in range(12)]
        for worker in workers: worker.start()
        for worker in workers: worker.join()
        self.assertEqual(errors, [])
        alert = store.list_alerts()[0]
        self.assertEqual(alert["occurrences"], 12)
        self.assertEqual(store.verify_event_chain(), (True, []))
        self.assertEqual(store.health_check()["event_count"], 12)


if __name__ == "__main__":
    unittest.main()
