"""INVEST AI OBSERVABILITY — telemetria, auditoria e autodiagnostico."""

__version__ = "0.1.0"

from investai_observability.alerts import AlertEngine
from investai_observability.diagnostics import SelfDiagnostic
from investai_observability.models import (
    DiagnosticReport, MonitorFinding, MonitorResult, MonitorStatus, Severity,
)
from investai_observability.monitors import (
    DataMonitor, ModelMonitor, RiskMonitor, population_stability_index,
)
from investai_observability.service import ObservabilityService
from investai_observability.runtime import MonitoringRuntime
from investai_observability.store import GENESIS_HASH, ObservabilityStore

__all__ = [
    "AlertEngine", "DataMonitor", "DiagnosticReport", "GENESIS_HASH",
    "ModelMonitor", "MonitorFinding", "MonitorResult", "MonitorStatus",
    "MonitoringRuntime", "ObservabilityService", "ObservabilityStore", "RiskMonitor", "SelfDiagnostic",
    "Severity", "population_stability_index", "__version__",
]
