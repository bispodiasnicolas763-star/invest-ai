"""Testes do investai_core.monitoring — health checks."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.monitoring import (
    HealthRegistry,
    HealthResult,
    database_health,
)
from investai_core.storage import Database


class TestHealthRegistry(unittest.TestCase):
    def test_register_and_run(self):
        registry = HealthRegistry()
        registry.register(
            "ok", lambda: HealthResult("ok", True, "tudo bem")
        )
        results = registry.check_all()
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].ok)
        self.assertTrue(registry.healthy())

    def test_duplicate_name_rejected(self):
        registry = HealthRegistry()
        registry.register("a", lambda: HealthResult("a", True))
        with self.assertRaises(ValueError):
            registry.register("a", lambda: HealthResult("a", True))

    def test_invalid_registration(self):
        registry = HealthRegistry()
        with self.assertRaises(ValueError):
            registry.register("", lambda: HealthResult("x", True))
        with self.assertRaises(ValueError):
            registry.register("x", "nao e funcao")

    def test_failing_check_is_captured(self):
        registry = HealthRegistry()
        registry.register("boom", self._explode)
        results = registry.check_all()
        self.assertFalse(results[0].ok)
        self.assertIn("estouro", results[0].detail)
        self.assertFalse(registry.healthy())

    def test_wrong_return_type_is_captured(self):
        registry = HealthRegistry()
        registry.register("errado", lambda: "nao sou HealthResult")
        results = registry.check_all()
        self.assertFalse(results[0].ok)

    @staticmethod
    def _explode():
        raise RuntimeError("estouro controlado")


class TestDatabaseHealth(unittest.TestCase):
    def test_healthy_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "core.db")
            result = database_health(db)
            self.assertEqual(result.name, "database")
            self.assertTrue(result.ok, result.detail)

    def test_corrupt_file_reports_not_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "quebrado.db"
            path.write_bytes(b"isto nao e um sqlite valido" * 10)
            result = database_health(Database(path))
            self.assertFalse(result.ok)


if __name__ == "__main__":
    unittest.main(verbosity=2)
