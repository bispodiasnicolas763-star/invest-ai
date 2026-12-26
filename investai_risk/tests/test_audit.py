"""Testes do investai_risk.audit — cadeia de hash de auditoria."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.errors import StorageError
from investai_core.storage import Database
from investai_risk.audit import GENESIS_HASH, RiskAuditLog


class TestRiskAuditLog(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "audit.db")
        self.audit = RiskAuditLog(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_record_and_count(self):
        entry = self.audit.record(
            "AUTH_ISSUED", {"asset": "BTCUSDT", "qty": 1.0},
            correlation_id="abc",
        )
        self.assertEqual(entry["seq"], 1)
        self.assertEqual(entry["prev_hash"], GENESIS_HASH)
        self.assertEqual(len(entry["hash"]), 64)
        self.assertEqual(self.audit.count(), 1)

    def test_chain_links_successively(self):
        first = self.audit.record("A", {"n": 1})
        second = self.audit.record("B", {"n": 2})
        third = self.audit.record("C", {"n": 3})
        self.assertEqual(second["prev_hash"], first["hash"])
        self.assertEqual(third["prev_hash"], second["hash"])
        ok, problems = self.audit.verify_chain()
        self.assertTrue(ok, problems)

    def test_verify_detects_payload_tampering(self):
        self.audit.record("A", {"risk": "BAIXO"})
        self.audit.record("B", {"risk": "MEDIO"})
        # invasor altera o registro passado direto no SQLite
        with self.db.connect() as con:
            con.execute(
                "UPDATE risk_audit_events SET payload = ? WHERE seq = 1",
                ('{"risk":"ALTO",...alterado}',),
            )
        ok, problems = self.audit.verify_chain()
        self.assertFalse(ok)
        self.assertTrue(any("seq 1" in p for p in problems), problems)

    def test_verify_detects_removed_event(self):
        self.audit.record("A", {"n": 1})
        self.audit.record("B", {"n": 2})
        self.audit.record("C", {"n": 3})
        with self.db.connect() as con:
            con.execute(
                "DELETE FROM risk_audit_events WHERE seq = 2"
            )
        ok, problems = self.audit.verify_chain()
        self.assertFalse(ok)
        self.assertTrue(
            any("sequencia quebrada" in p for p in problems), problems
        )

    def test_entries_filter_and_order(self):
        self.audit.record("A", {"n": 1})
        self.audit.record("B", {"n": 2})
        self.audit.record("A", {"n": 3})
        all_entries = self.audit.entries()
        self.assertEqual([e["seq"] for e in all_entries], [1, 2, 3])
        only_a = self.audit.entries(kind="A")
        self.assertEqual([e["seq"] for e in only_a], [1, 3])
        limited = self.audit.entries(limit=2)
        self.assertEqual(len(limited), 2)

    def test_invalid_kind(self):
        with self.assertRaises(ValueError):
            self.audit.record("", {})

    def test_invalid_table_name(self):
        with self.assertRaises(StorageError):
            RiskAuditLog(self.db, table="audit; DROP TABLE x")

    def test_empty_chain_is_ok(self):
        ok, problems = self.audit.verify_chain()
        self.assertTrue(ok)
        self.assertEqual(problems, [])

    def test_events_are_json_serializable(self):
        import json

        self.audit.record("A", {"nested": {"list": [1, 2, "x"]}})
        entry = self.audit.entries()[0]
        self.assertEqual(entry["payload"]["nested"]["list"][2], "x")
        json.dumps(entry["payload"])

    def test_non_json_and_non_finite_payloads_are_rejected(self):
        with self.assertRaises(ValueError):
            self.audit.record("BAD", {"object": object()})
        with self.assertRaises(ValueError):
            self.audit.record("BAD", {"nan": float("nan")})
        with self.assertRaises(ValueError):
            self.audit.record("BAD", {"infinity": float("inf")})
        self.assertEqual(self.audit.count(), 0)

    def test_concurrent_appends_keep_a_single_hash_chain(self):
        from concurrent.futures import ThreadPoolExecutor

        count = 40
        with ThreadPoolExecutor(max_workers=8) as pool:
            entries = list(pool.map(
                lambda number: self.audit.record("CONCURRENT", {"n": number}),
                range(count),
            ))
        self.assertEqual(len(entries), count)
        self.assertEqual(self.audit.count(), count)
        stored = self.audit.entries()
        self.assertEqual([item["seq"] for item in stored],
                         list(range(1, count + 1)))
        ok, problems = self.audit.verify_chain()
        self.assertTrue(ok, problems)

    def test_invalid_limit_is_rejected(self):
        for value in (-1, True, 1.5, "2"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.audit.entries(limit=value)

    def test_sequence_gap_detected(self):
        self.audit.record("A", {"n": 1})
        # registro manual fora de ordem
        with self.db.connect() as con:
            con.execute(
                "INSERT INTO risk_audit_events "
                "(seq, ts, correlation_id, kind, payload, prev_hash, "
                " hash) VALUES (99, 't', NULL, 'X', '{}', 'h', 'h2')"
            )
        ok, problems = self.audit.verify_chain()
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main(verbosity=2)
