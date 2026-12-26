"""Contrato de dependencias entre pacotes (matriz declarada).

Regra arquitetural: um pacote so importa os modulos da sua linha
"cima" (core <- data/quant/risk/brain). Nao ha dependencia circular
nem import proibido (ex.: BRAIN -> RISK, DATA -> QUANT).

    investai_core   -> (legado: somente config.settings)
    investai_data   -> investai_core
    investai_quant  -> investai_core
    investai_risk   -> investai_core + legado (core, simulation)
    investai_brain  -> investai_core + investai_quant + investai_data
    investai_observability -> investai_core (sem dependencia de negocio)
"""

import ast
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ROOT = Path(__file__).resolve().parents[1]

MATRIX = {
    "investai_core": {"config"},
    "investai_data": {"investai_core"},
    "investai_quant": {"investai_core"},
    "investai_risk": {"investai_core", "core", "simulation"},
    "investai_brain": {
        "investai_core", "investai_quant", "investai_data",
    },
    "investai_observability": {"investai_core"},
}


def top_level_imports(package_dir: Path) -> set:
    found = set()
    for path in package_dir.rglob("*.py"):
        tree = ast.parse(
            path.read_text(encoding="utf-8"), filename=str(path)
        )
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    found.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # relativo: interno do pacote
                    continue
                if node.module:
                    found.add(node.module.split(".")[0])
    return found


class TestDependencyMatrix(unittest.TestCase):
    def test_every_package_exists(self):
        for name in MATRIX:
            self.assertTrue(
                (ROOT / name).is_dir(), f"Pacote ausente: {name}"
            )

    def test_imports_within_allowed_set(self):
        for name, allowed in MATRIX.items():
            imports = top_level_imports(ROOT / name)
            # o proprio pacote e sempre permitido; stdlib tambem
            imports.discard(name)
            imports -= set(sys.stdlib_module_names)
            violations = imports - allowed
            self.assertEqual(
                violations,
                set(),
                f"{name} importou modulos fora da matriz: "
                f"{sorted(violations)}",
            )

    def test_orchestrator_runtime_uses_only_shared_data_and_quant_contracts(self):
        runtime_files = [
            ROOT / "investai_orchestrator" / "engine.py",
            ROOT / "investai_orchestrator" / "__init__.py",
        ]
        found = set()
        for path in runtime_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    found.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    found.add(node.module.split(".")[0])
        found -= set(sys.stdlib_module_names)
        allowed = {"investai_core", "investai_quant", "investai_data", "investai_orchestrator"}
        self.assertLessEqual(found, allowed)
        for forbidden in ("investai_risk", "investai_brain", "simulation", "core", "markets"):
            self.assertNotIn(forbidden, found)

    def test_no_package_imports_brain_illegally(self):
        """Nenhum pacote depende do BRAIN (ele e a folha consultiva)."""
        for name in MATRIX:
            if name == "investai_brain":
                continue
            imports = top_level_imports(ROOT / name)
            self.assertNotIn(
                "investai_brain", imports,
                f"{name} nao deve importar investai_brain",
            )

    def test_core_has_no_risk_or_execution_imports(self):
        imports = top_level_imports(ROOT / "investai_core")
        for forbidden in ("simulation", "investai_risk",
                          "investai_brain"):
            self.assertNotIn(forbidden, imports)

    def test_data_and_quant_are_pure(self):
        """DATA e QUANT nao tocam em risco/execucao/decisao."""
        for name in ("investai_data", "investai_quant"):
            imports = top_level_imports(ROOT / name)
            for forbidden in ("core", "simulation", "markets",
                              "investai_risk", "investai_brain"):
                self.assertNotIn(
                    forbidden, imports,
                    f"{name} nao pode importar {forbidden}",
                )

    def test_brain_cannot_touch_risk_or_execution(self):
        imports = top_level_imports(ROOT / "investai_brain")
        for forbidden in ("core", "simulation", "markets",
                          "investai_risk", "scripts", "config"):
            self.assertNotIn(
                forbidden, imports,
                f"investai_brain nao pode importar {forbidden}",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
