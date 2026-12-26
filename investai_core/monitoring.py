"""Monitoramento basico de saude (health checks) por modulo.

Cada pacote pode registrar as proprias checagens; o CORE nao conhece
regras de negocio — apenas executa e agrega resultados.
"""

from dataclasses import dataclass
from typing import Callable

from investai_core.errors import StorageError


@dataclass(frozen=True)
class HealthResult:
    name: str
    ok: bool
    detail: str = ""


class HealthRegistry:
    """Registro de health checks nomeados e execucao agregada."""

    def __init__(self):
        self._checks: dict = {}

    def register(self, name: str, check: Callable[[], HealthResult]) -> None:
        if not name or not isinstance(name, str):
            raise ValueError("Health check deve ter nome nao-vazio.")
        if name in self._checks:
            raise ValueError(f"Health check duplicado: {name}")
        if not callable(check):
            raise ValueError(f"Health check {name} nao e chamavel.")
        self._checks[name] = check

    def check_all(self) -> list:
        results = []
        for name, check in self._checks.items():
            try:
                result = check()
                if not isinstance(result, HealthResult):
                    raise TypeError(
                        f"check {name} retornou {type(result).__name__}"
                    )
                results.append(result)
            except Exception as exc:  # health nunca pode derrubar o app
                results.append(HealthResult(name, False, str(exc)))
        return results

    def healthy(self) -> bool:
        return all(result.ok for result in self.check_all())


def database_health(database) -> HealthResult:
    """Checa a integridade de um investai_core.storage.Database."""
    try:
        with database.connect() as con:
            row = con.execute("PRAGMA quick_check").fetchone()
        ok = row is not None and str(row[0]).lower() == "ok"
        return HealthResult(
            "database",
            ok,
            "integro" if ok else f"quick_check: {row[0] if row else '?'}",
        )
    except StorageError as exc:
        return HealthResult("database", False, str(exc))
