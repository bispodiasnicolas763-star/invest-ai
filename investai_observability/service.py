"""Fachada para registrar telemetria e processar resultados de monitores."""

from __future__ import annotations

from investai_observability.alerts import AlertEngine
from investai_observability.diagnostics import SelfDiagnostic
from investai_observability.models import MonitorResult
from investai_observability.store import ObservabilityStore


class ObservabilityService:
    """API de integracao simples para ORCHESTRATOR e aplicacao.

    Erros de telemetria devem ser capturados pelo chamador que protege o
    caminho analitico; este servico nao tenta decidir ou autorizar trades.
    """

    def __init__(self, store: ObservabilityStore):
        if not isinstance(store, ObservabilityStore):
            raise TypeError("store deve ser ObservabilityStore")
        self.store = store
        self.alerts = AlertEngine(store)
        self.diagnostics = SelfDiagnostic(store)

    def record_event(self, component: str, event_type: str, *,
                     severity: str = "INFO", payload: dict | None = None,
                     correlation_id: str | None = None,
                     occurred_at=None, event_id: str | None = None) -> dict:
        return self.store.record_event(
            component, event_type, severity=severity, payload=payload,
            correlation_id=correlation_id, occurred_at=occurred_at,
            event_id=event_id,
        )

    def record_metric(self, name: str, value: float, *, source: str,
                      unit: str | None = None, labels: dict | None = None,
                      recorded_at=None, metric_id: str | None = None) -> dict:
        return self.store.record_metric(
            name, value, source=source, unit=unit, labels=labels,
            recorded_at=recorded_at, metric_id=metric_id,
        )

    def observe(self, result: MonitorResult) -> dict:
        if not isinstance(result, MonitorResult):
            raise TypeError("result deve ser MonitorResult")
        event = self.store.record_event(
            result.component, "MONITOR_EVALUATED",
            severity=("CRITICAL" if result.status.value == "CRITICAL" else
                      "WARNING" if result.status.value in ("WARNING", "UNKNOWN") else "INFO"),
            payload=result.to_dict(), occurred_at=result.checked_at,
        )
        metric_results = []
        for name, value in result.metrics.items():
            if isinstance(value, bool):
                numeric = float(value)
            elif isinstance(value, (int, float)):
                try:
                    numeric = float(value)
                except (OverflowError, TypeError, ValueError):
                    continue
            else:
                continue
            if not __import__("math").isfinite(numeric):
                continue
            metric_results.append(self.store.record_metric(
                f"{result.component}.{name}", numeric,
                source=result.component,
                labels={"monitor_status": result.status.value},
                recorded_at=result.checked_at,
            ))
        alert_result = self.alerts.process(result)
        return {
            "event": event,
            "metrics_recorded": len(metric_results),
            "alerts": alert_result,
        }
