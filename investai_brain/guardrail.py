"""Guardrail estrutural: o Brain nao pode importar modulos proibidos.

Verificacao por AST (sem executar codigo): qualquer import de um
modulo proibido em investai_brain/** vira violacao — e o teste do
pacote FALHA. Isso garante mecanicamente que a IA consultiva nao
encosta em execucao, risco, decisao ou dados externos de corretora.

Modulos proibidos (top-level):
- core         -> risco/decisao/orquestrador (o Brain nao decide)
- simulation   -> execucao simulada (o Brain nao abre posicoes)
- markets      -> provedores de corretora (o Brain nao consome feed)
- config       -> parametros de risco (o Brain nao os altera)
- scripts      -> ferramentas de manutencao
- investai_risk-> pacote de risco (separacao fisica Brain x RISK)

Permitidos: stdlib, investai_core, investai_quant, investai_data.
"""

import ast
from pathlib import Path

from investai_core.errors import GuardrailError

FORBIDDEN_MODULES = frozenset(
    {
        "core",
        "simulation",
        "markets",
        "config",
        "scripts",
        "investai_risk",
    }
)


def _iter_imports(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                continue  # import relativo interno do pacote
            if node.module:
                yield node.lineno, node.module


def check_imports(source: str, filename: str = "<fonte>") -> list:
    """Retorna violacoes [{line, module}] de um codigo-fonte."""
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise GuardrailError(
            f"Erro de sintaxe ao auditar {filename}: {exc}"
        ) from exc

    violations = []
    for line, module in _iter_imports(tree):
        top = module.split(".")[0]
        if top in FORBIDDEN_MODULES:
            violations.append(
                {"file": filename, "line": line, "module": module}
            )
    return violations


def assert_imports_safe(source: str,
                        filename: str = "<fonte>") -> None:
    """Levanta GuardrailError se houver import proibido."""
    violations = check_imports(source, filename)
    if violations:
        detalhes = "; ".join(
            f"{v['file']}:{v['line']} importa {v['module']}"
            for v in violations
        )
        raise GuardrailError(
            f"VIOLACAO DE GUARDRAIL (IA advisory-only): {detalhes}"
        )


def audit_package(package_dir) -> dict:
    """Audita TODOS os .py do pacote (incluindo testes internos).

    Retorna {"files": n, "violations": [...]}.
    """
    root = Path(package_dir)
    if not root.is_dir():
        raise GuardrailError(
            f"Diretorio inexistente para auditoria: {root}"
        )

    violations = []
    files = 0
    for path in sorted(root.rglob("*.py")):
        files += 1
        source = path.read_text(encoding="utf-8")
        violations.extend(
            check_imports(source, filename=str(path.relative_to(root)))
        )
    return {"files": files, "violations": violations}
