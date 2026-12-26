"""Autodiagnostico com health checks isolados e evidencias explicitas."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

from investai_core.monitoring import HealthRegistry, HealthResult, database_health
from investai_observability.models import DiagnosticReport, MonitorStatus
from investai_observability.store import ObservabilityStore


class SelfDiagnostic:
    """Executa verificacoes sem modificar configuracao nem estado financeiro."""

    def __init__(self, store: ObservabilityStore,
                 registry: HealthRegistry | None = None):
        if not isinstance(store, ObservabilityStore):
            raise TypeError("store deve ser ObservabilityStore")
        if registry is not None and not isinstance(registry, HealthRegistry):
            raise TypeError("registry deve ser HealthRegistry")
        self.store = store
        # Built-ins are reserved and cannot be shadowed by caller-supplied checks.
        self.registry = HealthRegistry()
        self.registry.register("observability_database", self._database_check)
        self.registry.register("event_chain", self._chain_check)
        self.registry.register("observability_tables", self._tables_check)
        if registry is not None:
            for name, check in registry._checks.items():
                self.registry.register(name, check)

    def _database_check(self) -> HealthResult:
        result = database_health(self.store.db)
        return HealthResult("observability_database", result.ok, result.detail)

    def _chain_check(self) -> HealthResult:
        ok, problems = self.store.verify_event_chain()
        return HealthResult(
            "event_chain", ok,
            "cadeia integra" if ok else "; ".join(problems[:5]),
        )

    def _tables_check(self) -> HealthResult:
        try:
            health = self.store.health_check()
            ok = health["database_ok"]
            detail = (
                f"events={health['event_count']}; metrics={health['metric_count']}; "
                f"open_alerts={health['open_alerts']}"
            )
            return HealthResult("observability_tables", ok, detail)
        except Exception as exc:
            return HealthResult("observability_tables", False, f"{type(exc).__name__}: {exc}")

    def register(self, name: str, check: Callable[[], HealthResult]) -> None:
        self.registry.register(name, check)

    def run(self) -> DiagnosticReport:
        checked = datetime.now(timezone.utc).isoformat()
        results = self.registry.check_all()
        checks = tuple({
            "name": item.name, "ok": item.ok, "detail": item.detail[:500],
        } for item in results)
        failed = [item.name for item in results if not item.ok]
        recommendations = []
        for name in failed:
            if name == "observability_database":
                recommendations.append("Investigue acesso, integridade e espaco do banco de observabilidade; nao apague os arquivos de evidencias.")
            elif name == "event_chain":
                recommendations.append("Isole uma copia do banco e investigue a quebra da cadeia; nao tente reparar ou reescrever eventos automaticamente.")
            else:
                recommendations.append(f"Investigue o health check '{name}' e mantenha operacoes dependentes em modo seguro.")
        if not failed:
            recommendations.append("Nenhuma falha foi detectada nos checks registrados; mantenha monitoramento e backups verificados.")
        status = MonitorStatus.CRITICAL if failed else MonitorStatus.OK
        return DiagnosticReport(checked, status, checks, tuple(recommendations))
