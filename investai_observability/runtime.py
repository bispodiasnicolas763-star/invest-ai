"""Coordenador sincrono dos monitores; nao inicia workers nem tarefas de fundo."""

from __future__ import annotations

from investai_observability.models import MonitorResult
from investai_observability.monitors import DataMonitor, ModelMonitor, RiskMonitor
from investai_observability.service import ObservabilityService


class MonitoringRuntime:
    """Executa os monitores configurados e persiste resultados/alertas.

    O chamador controla quando cada avaliacao ocorre (CLI, scheduler externo,
    tarefa Android ou processo principal). Este objeto nao cria threads,
    timers ou processos em background e nao executa acoes corretivas.
    """

    def __init__(self, service: ObservabilityService, *,
                 data_monitor: DataMonitor | None = None,
                 risk_monitor: RiskMonitor | None = None,
                 model_monitor: ModelMonitor | None = None):
        if not isinstance(service, ObservabilityService):
            raise TypeError("service deve ser ObservabilityService")
        self.service = service
        self.data_monitor = data_monitor or DataMonitor()
        self.risk_monitor = risk_monitor or RiskMonitor()
        self.model_monitor = model_monitor or ModelMonitor()
        if not isinstance(self.data_monitor, DataMonitor):
            raise TypeError("data_monitor invalido")
        if not isinstance(self.risk_monitor, RiskMonitor):
            raise TypeError("risk_monitor invalido")
        if not isinstance(self.model_monitor, ModelMonitor):
            raise TypeError("model_monitor invalido")

    def _persist(self, result: MonitorResult) -> dict:
        return {"result": result, "persistence": self.service.observe(result)}

    def evaluate_data(self, bars, *, timeframe: str, **kwargs) -> dict:
        return self._persist(self.data_monitor.evaluate(bars, timeframe=timeframe, **kwargs))

    def evaluate_risk(self, assessments, **kwargs) -> dict:
        return self._persist(self.risk_monitor.evaluate(assessments, **kwargs))

    def evaluate_model_predictions(self, predicted_returns, realized_returns, **kwargs) -> dict:
        return self._persist(self.model_monitor.evaluate_predictions(
            predicted_returns, realized_returns, **kwargs,
        ))

    def evaluate_feature_drift(self, reference_values, current_values, *,
                              feature_name: str, **kwargs) -> dict:
        return self._persist(self.model_monitor.evaluate_feature_drift(
            reference_values, current_values, feature_name=feature_name, **kwargs,
        ))

    def self_diagnostic(self):
        return self.service.diagnostics.run()
