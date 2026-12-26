"""INVEST AI CORE — infraestrutura central compartilhada.

Pacote 1 de 5 da arquitetura modular do INVEST AI.

Responsabilidades:
- Configuracoes e gerenciamento de ambientes (AppConfig)
- Banco de dados e migrations (Database, MigrationRunner)
- Logs estruturados, erros e monitoramento basico
- Interfaces e contratos compartilhados (Bar, AssetClass, Timeframe)

Seguranca: o modo de execucao e SOMENTE "SIMULATION"; qualquer tentativa
de configurar modo de execucao real falha com ConfigError. Os limites de
risco sao lidos exclusivamente de config.settings e NAO podem ser
sobrescritos por variaveis de ambiente.
"""

from investai_core.clock import Clock, FrozenClock, SystemClock
from investai_core.config import AppConfig
from investai_core.contracts import AssetClass, Bar, Timeframe, timeframe_ms
from investai_core.errors import (
    BrainError,
    ConfigError,
    ContractError,
    DataError,
    GuardrailError,
    InvestCoreError,
    ProviderError,
    StorageError,
    ValidationError,
)
from investai_core.ids import config_hash, new_id
from investai_core.risk_contracts import (
    RISK_CONTRACT_VERSION, RiskAssessmentRequest, RiskAssessmentResult,
)
from investai_core.logging import (
    correlation,
    current_correlation,
    get_logger,
    setup_logging,
)
from investai_core.monitoring import (
    HealthRegistry,
    HealthResult,
    database_health,
)
from investai_core.storage import Database, MigrationRunner

__version__ = "0.1.0"

__all__ = [
    "AppConfig",
    "AssetClass",
    "Bar",
    "BrainError",
    "Clock",
    "ConfigError",
    "ContractError",
    "DataError",
    "Database",
    "FrozenClock",
    "GuardrailError",
    "HealthRegistry",
    "HealthResult",
    "InvestCoreError",
    "MigrationRunner",
    "ProviderError",
    "RISK_CONTRACT_VERSION",
    "RiskAssessmentRequest",
    "RiskAssessmentResult",
    "StorageError",
    "SystemClock",
    "Timeframe",
    "ValidationError",
    "__version__",
    "config_hash",
    "correlation",
    "current_correlation",
    "database_health",
    "get_logger",
    "new_id",
    "setup_logging",
    "timeframe_ms",
]
