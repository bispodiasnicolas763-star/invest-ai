"""Testes do guardrail AST do BRAIN (IA advisory-only)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import investai_brain
from investai_brain.guardrail import (
    FORBIDDEN_MODULES,
    assert_imports_safe,
    audit_package,
    check_imports,
)
from investai_core.errors import GuardrailError

BRAIN_DIR = Path(investai_brain.__file__).resolve().parent


class TestCheckImports(unittest.TestCase):
    def test_forbidden_import_detected(self):
        violations = check_imports("import simulation.engine")
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["module"], "simulation.engine")

    def test_forbidden_from_import_detected(self):
        violations = check_imports("from core.risk.manager import x")
        self.assertEqual(violations[0]["module"], "core.risk.manager")

    def test_risk_package_is_forbidden(self):
        violations = check_imports("import investai_risk")
        self.assertEqual(violations[0]["module"], "investai_risk")

    def test_submodule_top_level_checked(self):
        violations = check_imports("from markets.data_feed import f")
        self.assertEqual(violations[0]["module"], "markets.data_feed")

    def test_allowed_imports_pass(self):
        source = (
            "import json\n"
            "from math import sqrt\n"
            "from investai_core.storage import Database\n"
            "from investai_quant.indicators import rsi\n"
        )
        self.assertEqual(check_imports(source), [])

    def test_relative_imports_ignored(self):
        source = "from .knowledge import KnowledgeBase\n"
        self.assertEqual(check_imports(source), [])

    def test_config_and_scripts_forbidden(self):
        self.assertIn("config", FORBIDDEN_MODULES)
        self.assertIn("scripts", FORBIDDEN_MODULES)
        violations = check_imports("import config.settings")
        self.assertEqual(violations[0]["module"], "config.settings")

    def test_assert_imports_safe_raises(self):
        with self.assertRaises(GuardrailError):
            assert_imports_safe("import simulation")

    def test_assert_imports_safe_ok(self):
        assert_imports_safe("import investai_core", filename="x.py")

    def test_syntax_error_raises_guardrail(self):
        with self.assertRaises(GuardrailError):
            check_imports("def (:")

    def test_line_numbers_reported(self):
        source = "import json\nimport simulation\n"
        violations = check_imports(source, filename="mod.py")
        self.assertEqual(violations[0]["line"], 2)
        self.assertEqual(violations[0]["file"], "mod.py")


class TestPackageAudit(unittest.TestCase):
    def test_brain_package_has_no_violations(self):
        """AUDITORIA REAL: nenhum modulo do BRAIN importa proibidos."""
        result = audit_package(BRAIN_DIR)
        self.assertGreater(result["files"], 5)
        self.assertEqual(
            result["violations"],
            [],
            f"Violacoes de guardrail: {result['violations']}",
        )

    def test_audit_counts_python_files(self):
        result = audit_package(BRAIN_DIR)
        actual = len(list(BRAIN_DIR.rglob("*.py")))
        self.assertEqual(result["files"], actual)

    def test_missing_dir_raises(self):
        with self.assertRaises(GuardrailError):
            audit_package(BRAIN_DIR / "nao_existe")


if __name__ == "__main__":
    unittest.main(verbosity=2)
