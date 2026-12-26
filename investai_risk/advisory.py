"""Avaliacao consultiva versionada de snapshots de carteira.

Nao emite autorizacoes, nao consome nonce e nao abre/fecha posicoes. O
SimulationEngine continua reavaliando a politica dentro da transacao final.
"""

import hashlib
import json
from collections.abc import Mapping
from datetime import datetime, timezone
from math import isfinite

from investai_core.ids import new_id
from investai_core.risk_contracts import (
    RISK_CONTRACT_VERSION,
    RiskAssessmentRequest,
    RiskAssessmentResult,
)
from investai_risk.portfolio import PortfolioLimits, PortfolioRiskManager


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_datetime(value):
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError("snapshot_at deve ser datetime ou ISO-8601")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("snapshot_at deve possuir fuso horario")
    return parsed.astimezone(timezone.utc)


class PortfolioRiskAdvisory:
    """Avalia requests contra uma politica imutavel/hashada.

    `policy_snapshot` deve ser o objeto `portfolio_policy` retornado por
    `SimulationEngine.get_portfolio_risk_snapshot()`. O hash e recalculado
    localmente; qualquer divergencia invalida o assessor.
    """

    def __init__(self, policy_snapshot, *, account_id: str,
                 max_snapshot_age_seconds: float = 30.0):
        if not isinstance(account_id, str) or not account_id.strip():
            raise ValueError("account_id e obrigatorio para vincular a politica")
        if not isinstance(policy_snapshot, Mapping):
            raise ValueError("policy_snapshot deve ser um mapeamento")
        limits = policy_snapshot.get("limits")
        metadata = policy_snapshot.get("metadata")
        supplied_hash = policy_snapshot.get("config_hash")
        if not isinstance(limits, Mapping) or not isinstance(metadata, Mapping):
            raise ValueError("snapshot de politica incompleto")
        if not isinstance(supplied_hash, str) or len(supplied_hash) != 64:
            raise ValueError("config_hash invalido")
        try:
            int(supplied_hash, 16)
        except ValueError:
            raise ValueError("config_hash deve ser SHA-256 hexadecimal") from None
        canonical = json.dumps(
            {"limits": dict(limits), "metadata": dict(metadata)},
            sort_keys=True, separators=(",", ":"), allow_nan=False,
        )
        actual_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if actual_hash != supplied_hash:
            raise ValueError("hash da politica nao confere")
        if (isinstance(max_snapshot_age_seconds, bool)
                or not isinstance(max_snapshot_age_seconds, (int, float))
                or not isfinite(float(max_snapshot_age_seconds))
                or max_snapshot_age_seconds <= 0):
            raise ValueError("max_snapshot_age_seconds deve ser positivo e finito")
        self.limits = PortfolioLimits(**dict(limits))
        self.metadata_by_symbol = dict(metadata)
        self.policy_hash = supplied_hash
        self.account_id = account_id.strip()
        self.max_snapshot_age_seconds = float(max_snapshot_age_seconds)
        self._manager = PortfolioRiskManager(self.limits)

    @classmethod
    def from_engine(cls, engine, *, max_snapshot_age_seconds: float = 30.0):
        getter = getattr(engine, "get_portfolio_risk_snapshot", None)
        if not callable(getter):
            raise TypeError("engine deve expor get_portfolio_risk_snapshot()")
        snapshot = getter()
        policy = snapshot.get("portfolio_policy") if isinstance(snapshot, Mapping) else None
        account_id = snapshot.get("account_id") if isinstance(snapshot, Mapping) else None
        if policy is None:
            raise ValueError("conta nao possui politica multidimensional configurada")
        return cls(
            policy, account_id=account_id,
            max_snapshot_age_seconds=max_snapshot_age_seconds,
        )

    def _not_assessed(self, request, code, age=None):
        return RiskAssessmentResult(
            request_id=request.request_id,
            account_id=request.account_id,
            asset=request.asset,
            strategy=request.strategy,
            status="NOT_ASSESSED",
            reason_code=code,
            policy_hash=request.policy_hash,
            assessed_at=_now(),
            snapshot_age_seconds=age,
        )

    def assess(self, request: RiskAssessmentRequest) -> RiskAssessmentResult:
        if not isinstance(request, RiskAssessmentRequest):
            raise TypeError("request deve ser RiskAssessmentRequest")
        if request.schema_version != RISK_CONTRACT_VERSION:
            return self._not_assessed(request, "UNSUPPORTED_CONTRACT_VERSION")
        if request.account_id != self.account_id:
            return self._not_assessed(request, "ACCOUNT_CONTEXT_MISMATCH")
        if request.policy_hash != self.policy_hash:
            return self._not_assessed(request, "POLICY_HASH_MISMATCH")

        now = _now()
        age = (now - request.snapshot_at).total_seconds()
        if age < -5.0:
            return self._not_assessed(request, "SNAPSHOT_FROM_FUTURE", 0.0)
        age = max(age, 0.0)
        if age > self.max_snapshot_age_seconds:
            return self._not_assessed(request, "STALE_SNAPSHOT", age)

        try:
            report = self._manager.check_snapshot(
                list(request.open_positions),
                request.equity,
                pending_opens=1,
                pending_notional=request.pending_notional,
                pending_symbol=request.asset,
                pending_risk=request.pending_risk,
                metadata_by_symbol=self.metadata_by_symbol,
                account_id=request.account_id,
            )
        except (TypeError, ValueError, KeyError) as exc:
            return self._not_assessed(
                request, f"INVALID_SNAPSHOT:{type(exc).__name__}", age
            )

        if report.ok:
            return RiskAssessmentResult(
                request_id=request.request_id,
                account_id=request.account_id,
                asset=request.asset,
                strategy=request.strategy,
                status="ASSESSED",
                reason_code="WITHIN_CONFIGURED_POLICY",
                policy_hash=request.policy_hash,
                assessed_at=now,
                snapshot_age_seconds=age,
            )
        return RiskAssessmentResult(
            request_id=request.request_id,
            account_id=request.account_id,
            asset=request.asset,
            strategy=request.strategy,
            status="BLOCKED",
            reason_code="PORTFOLIO_POLICY_VIOLATION",
            policy_hash=request.policy_hash,
            assessed_at=now,
            violations=tuple(report.violations),
            snapshot_age_seconds=age,
        )


class SimulationRiskRequestBuilder:
    """Adapta snapshot simulado + sizer explícito ao contrato ORCHESTRATOR/RISK.

    O sizer é obrigatório: o módulo não inventa notional ou risco por sinal.
    Assinatura do callback:
      sizer(asset, strategy, signal_dict, reference_price, timeframe)
        -> {"pending_notional": float, "pending_risk": float}
    """

    def __init__(self, engine, proposal_sizer):
        if not callable(getattr(engine, "get_portfolio_risk_snapshot", None)):
            raise TypeError("engine deve expor get_portfolio_risk_snapshot()")
        if not callable(proposal_sizer):
            raise TypeError("proposal_sizer deve ser callable")
        self.engine = engine
        self.proposal_sizer = proposal_sizer

    def build_request(self, *, asset, strategy, signal, timeframe, reference_price):
        if not isinstance(signal, Mapping):
            raise ValueError("signal deve ser um mapeamento")
        snapshot = self.engine.get_portfolio_risk_snapshot()
        if not isinstance(snapshot, Mapping) or snapshot.get("schema_version") != "1.0":
            raise ValueError("snapshot de carteira ausente ou incompatível")
        if snapshot.get("execution") != "DISABLED":
            raise ValueError("snapshot nao esta em modo consultivo")
        if not isinstance(snapshot.get("account_id"), str) or not snapshot["account_id"].strip():
            raise ValueError("snapshot sem account_id valido")
        policy = snapshot.get("portfolio_policy")
        if not isinstance(policy, Mapping):
            raise ValueError("politica multidimensional nao configurada")
        proposal = self.proposal_sizer(
            asset, strategy, dict(signal), float(reference_price), timeframe
        )
        if not isinstance(proposal, Mapping):
            raise ValueError("proposal_sizer deve retornar um mapeamento")
        required = {"pending_notional", "pending_risk"}
        if not required.issubset(proposal):
            raise ValueError("proposal_sizer precisa fornecer pending_notional e pending_risk")
        return RiskAssessmentRequest(
            request_id=new_id("riskreq"),
            account_id=str(snapshot["account_id"]),
            asset=str(asset).upper(),
            strategy=str(strategy),
            timeframe=str(timeframe),
            action=str(signal.get("action")),
            signal_strength=signal.get("strength"),
            reference_price=reference_price,
            equity=snapshot["equity"],
            open_positions=snapshot["open_positions"],
            pending_notional=proposal["pending_notional"],
            pending_risk=proposal["pending_risk"],
            policy_hash=policy["config_hash"],
            snapshot_at=_parse_datetime(snapshot["snapshot_at"]),
        )
