"""Contratos versionados de evaluacao consultiva de risco.

O contrato compartilha dados entre ORCHESTRATOR e RISK, mas nunca representa
uma autorizacao assinada ou uma instrucao de execucao financeira.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite
from collections.abc import Mapping
from types import MappingProxyType

from investai_core.errors import ContractError

RISK_CONTRACT_VERSION = "1.0"


def _number(value, name: str, *, minimum: float = 0.0, exclusive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractError(f"{name} deve ser numerico")
    number = float(value)
    if not isfinite(number) or (number <= minimum if exclusive else number < minimum):
        operator = ">" if exclusive else ">="
        raise ContractError(f"{name} deve ser finito e {operator} {minimum}")
    return number


def _freeze_json(value, path="payload"):
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not isfinite(value):
            raise ContractError(f"{path} contem numero nao-finito")
        return value
    if isinstance(value, Mapping):
        frozen = {}
        for key, item in value.items():
            if not isinstance(key, str) or not key:
                raise ContractError(f"{path} contem chave invalida")
            frozen[key] = _freeze_json(item, f"{path}.{key}")
        return MappingProxyType(frozen)
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_json(item, f"{path}[]") for item in value)
    raise ContractError(f"{path} contem tipo nao suportado: {type(value).__name__}")


def _thaw_json(value):
    if isinstance(value, Mapping):
        return {key: _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value


def _aware_datetime(value, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ContractError(f"{name} deve ser datetime com fuso horario")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class RiskAssessmentRequest:
    """Pedido de avaliacao de uma proposta sobre um snapshot de carteira."""

    request_id: str
    account_id: str
    asset: str
    strategy: str
    timeframe: str
    action: str
    signal_strength: float
    reference_price: float
    equity: float
    open_positions: tuple
    pending_notional: float
    pending_risk: float
    policy_hash: str
    snapshot_at: datetime
    schema_version: str = RISK_CONTRACT_VERSION

    def __post_init__(self):
        for name in ("request_id", "account_id", "asset", "strategy", "timeframe"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ContractError(f"{name} deve ser texto nao vazio")
            object.__setattr__(self, name, value.strip())
        if self.asset != self.asset.upper():
            raise ContractError("asset deve estar normalizado em maiusculas")
        if self.action not in ("LONG", "SHORT"):
            raise ContractError("action deve ser LONG ou SHORT")
        object.__setattr__(self, "signal_strength", _number(
            self.signal_strength, "signal_strength", minimum=0.0
        ))
        if self.signal_strength > 100:
            raise ContractError("signal_strength deve estar em [0, 100]")
        object.__setattr__(self, "reference_price", _number(
            self.reference_price, "reference_price", minimum=0.0, exclusive=True
        ))
        object.__setattr__(self, "equity", _number(
            self.equity, "equity", minimum=0.0, exclusive=True
        ))
        object.__setattr__(self, "pending_notional", _number(
            self.pending_notional, "pending_notional", minimum=0.0, exclusive=True
        ))
        object.__setattr__(self, "pending_risk", _number(
            self.pending_risk, "pending_risk", minimum=0.0
        ))
        if not isinstance(self.policy_hash, str) or len(self.policy_hash) != 64:
            raise ContractError("policy_hash deve ser SHA-256 hexadecimal")
        try:
            int(self.policy_hash, 16)
        except ValueError:
            raise ContractError("policy_hash deve ser SHA-256 hexadecimal") from None
        if self.schema_version != RISK_CONTRACT_VERSION:
            raise ContractError("versao de contrato de risco nao suportada")
        if not isinstance(self.open_positions, (list, tuple)):
            raise ContractError("open_positions deve ser lista/tupla")
        positions = tuple(_freeze_json(item, "open_positions") for item in self.open_positions)
        if any(not isinstance(item, Mapping) for item in positions):
            raise ContractError("cada posicao deve ser um mapeamento")
        object.__setattr__(self, "open_positions", positions)
        object.__setattr__(self, "snapshot_at", _aware_datetime(self.snapshot_at, "snapshot_at"))

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "request_id": self.request_id,
            "account_id": self.account_id,
            "asset": self.asset,
            "strategy": self.strategy,
            "timeframe": self.timeframe,
            "action": self.action,
            "signal_strength": self.signal_strength,
            "reference_price": self.reference_price,
            "equity": self.equity,
            "open_positions": [_thaw_json(item) for item in self.open_positions],
            "pending_notional": self.pending_notional,
            "pending_risk": self.pending_risk,
            "policy_hash": self.policy_hash,
            "snapshot_at": self.snapshot_at.isoformat(),
        }


@dataclass(frozen=True)
class RiskAssessmentResult:
    """Resultado consultivo; jamais contém autorização ou execução."""

    request_id: str
    account_id: str
    asset: str
    strategy: str
    status: str
    reason_code: str
    policy_hash: str
    assessed_at: datetime
    violations: tuple = ()
    snapshot_age_seconds: float | None = None
    authorization_issued: bool = False
    execution: str = "DISABLED"
    schema_version: str = RISK_CONTRACT_VERSION

    def __post_init__(self):
        for name in ("request_id", "account_id", "asset", "strategy", "reason_code"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ContractError(f"{name} deve ser texto nao vazio")
            object.__setattr__(self, name, value.strip())
        if self.status not in ("ASSESSED", "BLOCKED", "NOT_ASSESSED"):
            raise ContractError("status de risco invalido")
        if not isinstance(self.policy_hash, str) or len(self.policy_hash) != 64:
            raise ContractError("policy_hash deve ser SHA-256 hexadecimal")
        try:
            int(self.policy_hash, 16)
        except ValueError:
            raise ContractError("policy_hash deve ser SHA-256 hexadecimal") from None
        violations = tuple(str(item)[:300] for item in self.violations)
        object.__setattr__(self, "violations", violations)
        if self.status == "ASSESSED" and violations:
            raise ContractError("ASSESSED nao pode conter violacoes")
        if self.status == "BLOCKED" and not violations:
            raise ContractError("BLOCKED exige ao menos uma violacao")
        if self.authorization_issued is not False or self.execution != "DISABLED":
            raise ContractError("avaliacao consultiva nao pode autorizar execucao")
        object.__setattr__(self, "assessed_at", _aware_datetime(self.assessed_at, "assessed_at"))
        if self.snapshot_age_seconds is not None:
            object.__setattr__(self, "snapshot_age_seconds", _number(
                self.snapshot_age_seconds, "snapshot_age_seconds", minimum=0.0
            ))
        if self.schema_version != RISK_CONTRACT_VERSION:
            raise ContractError("versao de contrato de risco nao suportada")

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "request_id": self.request_id,
            "account_id": self.account_id,
            "asset": self.asset,
            "strategy": self.strategy,
            "status": self.status,
            "reason_code": self.reason_code,
            "policy_hash": self.policy_hash,
            "assessed_at": self.assessed_at.isoformat(),
            "snapshot_age_seconds": self.snapshot_age_seconds,
            "violations": list(self.violations),
            "authorization_issued": False,
            "execution": "DISABLED",
        }
