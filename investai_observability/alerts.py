"""Geracao persistente de alertas a partir de findings dos monitores."""

from __future__ import annotations

from investai_observability.models import MonitorResult
from investai_observability.store import ObservabilityStore


class AlertEngine:
    """Deduplica alertas ativos e resolve os que desapareceram.

    O escopo de resolucao e restrito ao componente do MonitorResult recebido;
    uma avaliacao de DATA nunca resolve alertas de RISK ou MODEL.
    """

    def __init__(self, store: ObservabilityStore):
        if not isinstance(store, ObservabilityStore):
            raise TypeError("store deve ser ObservabilityStore")
        self.store = store

    def process(self, result: MonitorResult) -> dict:
        if not isinstance(result, MonitorResult):
            raise TypeError("result deve ser MonitorResult")
        active_keys = set()
        raised = []
        for finding in result.findings:
            key = finding.dedupe_key or f"{result.component}:{finding.code}"
            active_keys.add(key)
            alert = self.store.set_alert(
                alert_key=key,
                component=result.component,
                code=finding.code,
                severity=finding.severity.value,
                title=finding.title,
                message=finding.message,
                details=finding.details,
                occurred_at=result.checked_at,
            )
            raised.append(alert)
        resolved = []
        # UNKNOWN significa ausencia de evidencia suficiente, nao recuperacao.
        # Portanto, findings anteriores permanecem ativos ate uma avaliacao OK/WARNING/CRITICAL.
        if result.status.value != "UNKNOWN":
            active_alerts = self.store._active_alerts(result.component)
        else:
            active_alerts = []
        for current in active_alerts:
            if current["alert_key"] not in active_keys:
                if self.store.resolve_alert(
                    current["alert_key"],
                    reason=f"finding_absent_in_{result.checked_at}",
                    occurred_at=result.checked_at,
                ):
                    resolved.append(current["alert_key"])
        return {
            "component": result.component,
            "raised_or_refreshed": len(raised),
            "resolved": resolved,
            "active_keys": sorted(active_keys),
        }

    def acknowledge(self, alert_key: str, *, actor: str) -> bool:
        return self.store.acknowledge_alert(alert_key, actor=actor)
