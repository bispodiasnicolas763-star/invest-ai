"""Orquestrador modular, somente analitico, para a cadeia DATA->QUANT->BRAIN.

Nao importa o motor legado, simulacao, broker ou Risk Gate. A camada gera
analises consultivas e explicita RISK_NOT_ASSESSED; nao autoriza nem envia
ordens. Cada ativo e isolado para que falhas parciais nao apaguem resultados
validos dos demais.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from investai_core.contracts import Bar
from investai_core.ids import new_id
from investai_core.risk_contracts import RiskAssessmentRequest, RiskAssessmentResult
from investai_quant.backtest import Backtester
from investai_quant.indicators import ema, rsi
from investai_quant.strategies import Strategy

_SYMBOL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class OrchestrationEvent:
    timestamp: str
    asset: str | None
    stage: str
    status: str
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp,
            "asset": self.asset,
            "stage": self.stage,
            "status": self.status,
            "details": dict(self.details),
        }


@dataclass(frozen=True)
class AssetAnalysis:
    asset: str
    status: str
    source: str | None
    timeframe: str
    bar_count: int
    last_bar_time: str | None
    last_close: float | None
    data_quality: dict
    signals: tuple
    backtests: tuple
    knowledge: dict | None
    advisory: dict | None
    errors: tuple
    risk_status: str = "NOT_ASSESSED"
    execution: str = "DISABLED"
    risk_assessments: tuple = ()

    def to_dict(self) -> dict:
        return {
            "asset": self.asset,
            "status": self.status,
            "source": self.source,
            "timeframe": self.timeframe,
            "bar_count": self.bar_count,
            "last_bar_time": self.last_bar_time,
            "last_close": self.last_close,
            "data_quality": dict(self.data_quality),
            "signals": [dict(item) for item in self.signals],
            "backtests": [dict(item) for item in self.backtests],
            "knowledge": self.knowledge,
            "advisory": self.advisory,
            "errors": [dict(item) for item in self.errors],
            "risk_status": self.risk_status,
            "risk_assessments": [dict(item) for item in self.risk_assessments],
            "execution": self.execution,
        }


@dataclass(frozen=True)
class OrchestrationReport:
    run_id: str
    started_at: str
    completed_at: str
    source: str
    timeframe: str
    assets: tuple
    events: tuple
    errors: tuple
    execution: str = "DISABLED"
    financial_orders_sent: bool = False
    risk_assessment: str = "NOT_PERFORMED_BY_ANALYTIC_ORCHESTRATOR"
    telemetry_errors: tuple = ()

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "source": self.source,
            "timeframe": self.timeframe,
            "assets": [asset.to_dict() for asset in self.assets],
            "events": [event.to_dict() for event in self.events],
            "errors": [dict(item) for item in self.errors],
            "execution": self.execution,
            "financial_orders_sent": self.financial_orders_sent,
            "risk_assessment": self.risk_assessment,
            "risk_authorization_issued": False,
            "telemetry_errors": [dict(item) for item in self.telemetry_errors],
        }


class AnalysisOrchestrator:
    """Coordena DATA, QUANT e BRAIN sem adquirir autoridade de execucao."""

    def __init__(
        self,
        data_service,
        strategies: list[Strategy] | tuple[Strategy, ...],
        *,
        advisor: Any | None = None,
        rag: Any | None = None,
        backtester: Backtester | None = None,
        minimum_bars: int = 20,
        risk_request_provider: Any | None = None,
        risk_assessor: Any | None = None,
        observability: Any | None = None,
    ):
        if not isinstance(strategies, (list, tuple)) or not strategies:
            raise ValueError("strategies deve ser lista/tupla nao-vazia")
        if any(not isinstance(strategy, Strategy) for strategy in strategies):
            raise TypeError("todas as estrategias devem implementar Strategy")
        names = [strategy.name for strategy in strategies]
        if len(set(names)) != len(names):
            raise ValueError("nomes de estrategias devem ser unicos no orquestrador")
        if (isinstance(minimum_bars, bool) or not isinstance(minimum_bars, int)
                or minimum_bars < 2):
            raise ValueError("minimum_bars deve ser inteiro >= 2")
        if not callable(getattr(data_service, "fetch", None)):
            raise TypeError("data_service deve expor fetch()")
        if advisor is not None and not callable(getattr(advisor, "advise", None)):
            raise TypeError("advisor deve expor advise()")
        if rag is not None and not callable(getattr(rag, "answer", None)):
            raise TypeError("rag deve expor answer()")
        if (risk_request_provider is None) != (risk_assessor is None):
            raise ValueError("risk_request_provider e risk_assessor devem ser configurados juntos")
        if risk_request_provider is not None and not callable(
            getattr(risk_request_provider, "build_request", None)
        ):
            raise TypeError("risk_request_provider deve expor build_request()")
        if risk_assessor is not None and not callable(getattr(risk_assessor, "assess", None)):
            raise TypeError("risk_assessor deve expor assess()")
        if observability is not None and not callable(getattr(observability, "record_event", None)):
            raise TypeError("observability deve expor record_event()")
        self.data_service = data_service
        self.strategies = tuple(strategies)
        self.advisor = advisor
        self.rag = rag
        self.backtester = backtester or Backtester()
        self.minimum_bars = max(minimum_bars, max(s.min_bars for s in strategies))
        self.risk_request_provider = risk_request_provider
        self.risk_assessor = risk_assessor
        self.observability = observability

    @staticmethod
    def _validate_symbols(symbols) -> list:
        if not isinstance(symbols, (list, tuple)) or not symbols or len(symbols) > 100:
            raise ValueError("symbols deve conter de 1 a 100 ativos")
        normalized = []
        seen = set()
        for raw in symbols:
            if not isinstance(raw, str) or not _SYMBOL_RE.fullmatch(raw.strip()):
                raise ValueError(f"simbolo invalido: {raw!r}")
            symbol = raw.strip().upper()
            if symbol in seen:
                raise ValueError(f"simbolo duplicado: {symbol}")
            seen.add(symbol)
            normalized.append(symbol)
        return normalized

    @staticmethod
    def _error(stage: str, exc: Exception) -> dict:
        return {
            "stage": stage,
            "type": type(exc).__name__,
            "message": str(exc)[:500],
        }

    @staticmethod
    def _risk_not_assessed(asset: str, strategy: str, reason_code: str,
                           *, action: str | None = None, message: str | None = None) -> dict:
        result = {
            "schema_version": "1.0",
            "request_id": None,
            "account_id": None,
            "asset": asset,
            "strategy": strategy,
            "action": action,
            "status": "NOT_ASSESSED",
            "reason_code": reason_code,
            "policy_hash": None,
            "violations": [],
            "authorization_issued": False,
            "execution": "DISABLED",
            "applicable": action in ("LONG", "SHORT"),
        }
        if message:
            result["message"] = message[:300]
        return result

    @staticmethod
    def _aggregate_risk_status(assessments: list[dict]) -> str:
        applicable = [item for item in assessments if item.get("applicable", True)]
        if not applicable:
            return "NOT_ASSESSED"
        statuses = {item.get("status") for item in applicable}
        if len(statuses) == 1:
            return next(iter(statuses))
        return "PARTIAL"

    def _assess_strategy_risk(self, asset: str, strategy: str, signal,
                              *, timeframe: str, reference_price: float) -> dict:
        action = signal.action
        if action == "FLAT":
            return self._risk_not_assessed(
                asset, strategy, "NO_DIRECTIONAL_SIGNAL", action=action
            )
        if self.risk_request_provider is None or self.risk_assessor is None:
            return self._risk_not_assessed(
                asset, strategy, "RISK_ADVISORY_NOT_CONFIGURED", action=action
            )
        signal_payload = {
            "action": action,
            "strength": float(signal.strength),
            "reason": dict(signal.reason),
        }
        try:
            request = self.risk_request_provider.build_request(
                asset=asset,
                strategy=strategy,
                signal=signal_payload,
                timeframe=timeframe,
                reference_price=reference_price,
            )
        except Exception as exc:
            return self._risk_not_assessed(
                asset, strategy, "RISK_REQUEST_BUILD_FAILED", action=action,
                message=f"{type(exc).__name__}: {exc}",
            )
        if not isinstance(request, RiskAssessmentRequest):
            return self._risk_not_assessed(
                asset, strategy, "INVALID_RISK_REQUEST_CONTRACT", action=action
            )
        if (request.asset != asset or request.strategy != strategy
                or request.action != action or request.timeframe != timeframe
                or request.signal_strength != float(signal.strength)
                or request.reference_price != float(reference_price)):
            return self._risk_not_assessed(
                asset, strategy, "RISK_REQUEST_CONTEXT_MISMATCH", action=action
            )
        try:
            result = self.risk_assessor.assess(request)
        except Exception as exc:
            return self._risk_not_assessed(
                asset, strategy, "RISK_ASSESSOR_FAILED", action=action,
                message=f"{type(exc).__name__}: {exc}",
            )
        if not isinstance(result, RiskAssessmentResult):
            return self._risk_not_assessed(
                asset, strategy, "INVALID_RISK_RESULT_CONTRACT", action=action
            )
        if (result.request_id != request.request_id
                or result.asset != asset or result.strategy != strategy
                or result.account_id != request.account_id
                or result.policy_hash != request.policy_hash
                or result.authorization_issued is not False
                or result.execution != "DISABLED"):
            return self._risk_not_assessed(
                asset, strategy, "RISK_RESULT_CONTEXT_MISMATCH", action=action
            )
        payload = result.to_dict()
        payload["action"] = action
        payload["applicable"] = True
        return payload

    def _analyze_asset(self, asset: str, *, source: str, timeframe: str,
                       limit: int, end_time, events: list) -> AssetAnalysis:
        errors = []
        signals = []
        backtests = []
        risk_assessments = []
        knowledge = None
        advisory = None
        bars = []
        source_name = None
        data_quality = {}

        try:
            fetched = self.data_service.fetch(
                source, asset, timeframe, limit=limit,
                end_time=end_time, persist=True,
            )
            bars = list(fetched.bars)
            source_name = fetched.source
            data_quality = dict(fetched.stats)
            events.append(OrchestrationEvent(
                _now(), asset, "DATA_FETCH", "OK",
                {"received": data_quality.get("received"),
                 "accepted": len(bars), "rejected": data_quality.get("rejected", 0)},
            ))
            if len(bars) < self.minimum_bars:
                raise ValueError(
                    f"Barras insuficientes: {len(bars)} < {self.minimum_bars}"
                )
            previous_time = None
            for index, bar in enumerate(bars):
                if not isinstance(bar, Bar):
                    raise ValueError(f"provider retornou objeto que nao e Bar no indice {index}")
                if bar.symbol.strip().upper() != asset:
                    raise ValueError("provider retornou barras de simbolo divergente")
                if bar.timeframe != timeframe:
                    raise ValueError("provider retornou timeframe divergente")
                if previous_time is not None and bar.open_time <= previous_time:
                    raise ValueError("provider retornou barras fora de ordem ou duplicadas")
                previous_time = bar.open_time
        except Exception as exc:
            error = self._error("DATA_FETCH", exc)
            errors.append(error)
            events.append(OrchestrationEvent(_now(), asset, "DATA_FETCH", "FAILED", error))
            return AssetAnalysis(
                asset, "FAILED", source_name, timeframe, len(bars), None, None,
                data_quality, (), (), None, None, tuple(errors),
            )

        last_bar = bars[-1]
        for strategy in self.strategies:
            try:
                signal = strategy.evaluate(bars)
                signals.append({
                    "strategy": strategy.name,
                    "action": signal.action,
                    "strength": signal.strength,
                    "reason": dict(signal.reason),
                })
            except Exception as exc:
                error = self._error(f"QUANT:{strategy.name}", exc)
                errors.append(error)
                events.append(OrchestrationEvent(
                    _now(), asset, f"QUANT:{strategy.name}", "FAILED", error,
                ))
                continue

            assessment = self._assess_strategy_risk(
                asset, strategy.name, signal, timeframe=timeframe,
                reference_price=last_bar.close,
            )
            risk_assessments.append(assessment)
            events.append(OrchestrationEvent(
                _now(), asset, f"RISK:{strategy.name}", assessment["status"],
                {"reason_code": assessment["reason_code"],
                 "policy_hash": assessment.get("policy_hash"),
                 "authorization_issued": False},
            ))

            try:
                report = self.backtester.run(
                    strategy, bars, symbol=asset, timeframe=timeframe,
                )
                backtests.append({
                    "strategy": strategy.name,
                    "metrics": dict(report.metrics),
                    "config_hash": report.config_hash,
                    "trade_count": len(report.trades),
                    "warnings": list(report.warnings),
                })
                events.append(OrchestrationEvent(
                    _now(), asset, f"QUANT_BACKTEST:{strategy.name}", "OK",
                    {"signal": signal.action, "trade_count": len(report.trades)},
                ))
            except Exception as exc:
                error = self._error(f"QUANT_BACKTEST:{strategy.name}", exc)
                errors.append(error)
                events.append(OrchestrationEvent(
                    _now(), asset, f"QUANT_BACKTEST:{strategy.name}", "FAILED", error,
                ))

        query = f"{asset} {timeframe} estrategia indicadores risco mercado"
        if self.rag is not None:
            try:
                answer = self.rag.answer(query, top_k=3)
                knowledge = answer.to_dict() if callable(getattr(answer, "to_dict", None)) else {
                    "answer": str(getattr(answer, "answer", "")),
                    "grounded": bool(getattr(answer, "grounded", False)),
                }
                events.append(OrchestrationEvent(
                    _now(), asset, "BRAIN:RAG", "GROUNDED" if knowledge.get("grounded") else "NO_EVIDENCE",
                    {"citations": len(knowledge.get("citations", []))},
                ))
            except Exception as exc:
                error = self._error("BRAIN:RAG", exc)
                errors.append(error)
                events.append(OrchestrationEvent(_now(), asset, "BRAIN:RAG", "FAILED", error))

        if self.advisor is not None:
            try:
                closes = [bar.close for bar in bars]
                fast = ema(closes, 5)[-1]
                slow = ema(closes, 20)[-1]
                rsi_value = rsi(closes, 14)[-1]
                advisory_obj = self.advisor.advise(
                    asset,
                    indicators={"ma_fast": fast, "ma_slow": slow, "rsi": rsi_value},
                    question=query,
                )
                advisory = advisory_obj.to_dict() if callable(
                    getattr(advisory_obj, "to_dict", None)
                ) else {"suggestion": str(getattr(advisory_obj, "suggestion", "SEM_SUGESTAO")),
                       "execution": "DESATIVADA"}
                events.append(OrchestrationEvent(
                    _now(), asset, "BRAIN:ADVISOR", "OK",
                    {"suggestion": advisory.get("suggestion"), "execution": "DISABLED"},
                ))
            except Exception as exc:
                error = self._error("BRAIN:ADVISOR", exc)
                errors.append(error)
                events.append(OrchestrationEvent(_now(), asset, "BRAIN:ADVISOR", "FAILED", error))

        if not risk_assessments:
            events.append(OrchestrationEvent(
                _now(), asset, "RISK_ASSESSMENT", "NOT_ASSESSED",
                {"reason_code": "NO_STRATEGY_SIGNAL", "authorization_issued": False},
            ))
        risk_status = self._aggregate_risk_status(risk_assessments)
        status = "OK" if not errors else ("PARTIAL" if signals or backtests else "FAILED")
        events.append(OrchestrationEvent(
            _now(), asset, "ASSET_COMPLETE", status,
            {"signals": len(signals), "backtests": len(backtests), "errors": len(errors)},
        ))
        return AssetAnalysis(
            asset=asset,
            status=status,
            source=source_name,
            timeframe=timeframe,
            bar_count=len(bars),
            last_bar_time=last_bar.open_time.isoformat(),
            last_close=last_bar.close,
            data_quality=data_quality,
            signals=tuple(signals),
            backtests=tuple(backtests),
            knowledge=knowledge,
            advisory=advisory,
            errors=tuple(errors),
            risk_status=risk_status,
            risk_assessments=tuple(risk_assessments),
        )

    def run(self, symbols, *, source: str, timeframe: str,
            limit: int = 100, end_time=None) -> OrchestrationReport:
        """Executa uma rodada; falha de um ativo nao cancela os demais."""
        assets = self._validate_symbols(symbols)
        if not isinstance(source, str) or not source.strip():
            raise ValueError("source obrigatorio")
        if not isinstance(timeframe, str) or not timeframe.strip():
            raise ValueError("timeframe obrigatorio")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 5000:
            raise ValueError("limit deve ser inteiro entre 1 e 5000")
        if end_time is not None and (
            not isinstance(end_time, datetime) or end_time.tzinfo is None
            or end_time.utcoffset() is None
        ):
            raise ValueError("end_time deve possuir fuso horario")

        run_id = new_id("run")
        started = _now()
        events = [OrchestrationEvent(started, None, "RUN_STARTED", "OK", {"run_id": run_id})]
        analyses = []
        run_errors = []
        for asset in assets:
            try:
                analysis = self._analyze_asset(
                    asset, source=source.strip(), timeframe=timeframe.strip(),
                    limit=limit, end_time=end_time, events=events,
                )
                analyses.append(analysis)
                run_errors.extend({"asset": asset, **error} for error in analysis.errors)
            except Exception as exc:
                error = self._error("ASSET_PIPELINE", exc)
                run_errors.append({"asset": asset, **error})
                events.append(OrchestrationEvent(_now(), asset, "ASSET_PIPELINE", "FAILED", error))
        completed = _now()
        events.append(OrchestrationEvent(
            completed, None, "RUN_COMPLETED", "PARTIAL" if run_errors else "OK",
            {"assets": len(analyses), "errors": len(run_errors)},
        ))
        telemetry_errors = []
        if self.observability is not None:
            for event in events:
                severity = (
                    "CRITICAL" if event.status == "FAILED" else
                    "WARNING" if event.status in ("PARTIAL", "BLOCKED", "NOT_ASSESSED", "NO_EVIDENCE") else
                    "INFO"
                )
                try:
                    self.observability.record_event(
                        "ORCHESTRATOR", event.stage, severity=severity,
                        payload={
                            "run_id": run_id, "asset": event.asset,
                            "status": event.status, "details": dict(event.details),
                        },
                        correlation_id=run_id, occurred_at=event.timestamp,
                    )
                except Exception as exc:
                    telemetry_errors.append({
                        "stage": event.stage, "type": type(exc).__name__,
                        "message": str(exc)[:300],
                    })
        return OrchestrationReport(
            run_id=run_id,
            started_at=started,
            completed_at=completed,
            source=source.strip(),
            timeframe=timeframe.strip(),
            assets=tuple(analyses),
            events=tuple(events),
            errors=tuple(run_errors),
            risk_assessment=(
                "ADVISORY_ONLY_NOT_AUTHORIZATION"
                if self.risk_assessor is not None
                else "NOT_PERFORMED_BY_ANALYTIC_ORCHESTRATOR"
            ),
            telemetry_errors=tuple(telemetry_errors),
        )
