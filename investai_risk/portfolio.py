"""Limites de PORTFOLIO (camada nova, acima do gate por operacao).

O SimulationEngine legado ja bloqueia por exposicao total (20%) e
risco-por-operacao (1%). Este modulo ADICIONA limites de carteira que o
legado nao possui: maximo de posicoes abertas e concentracao por
simbolo. A violacao gera RiskBlockedError — a MESMA classe legada
(importada, nao redefinida) — e o gate continua sendo o arbitro final.
"""

from dataclasses import dataclass, field
from math import isfinite
from numbers import Real
from collections.abc import Mapping
from types import MappingProxyType

from investai_risk.exposure import ExposureCalculator

try:
    from core.risk.manager import RiskBlockedError
except ImportError:  # pragma: no cover - pacote isolado sem legado
    class RiskBlockedError(Exception):
        """Fallback quando o legado nao esta importavel."""


@dataclass(frozen=True)
class PortfolioLimits:
    """Limites de carteira (imutaveis; nao confundir com RiskConfig)."""

    max_open_positions: int = 5
    max_concentration_percent: float = 40.0
    max_open_risk_percent: float = 2.0
    max_by_asset_class_percent: Mapping[str, float] = field(default_factory=dict)
    max_by_sector_percent: Mapping[str, float] = field(default_factory=dict)
    max_by_currency_percent: Mapping[str, float] = field(default_factory=dict)
    max_by_factor_percent: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self):
        if (isinstance(self.max_open_positions, bool)
                or not isinstance(self.max_open_positions, int)
                or self.max_open_positions < 1):
            raise ValueError("max_open_positions deve ser inteiro >= 1")
        for name, value in (
            ("max_concentration_percent", self.max_concentration_percent),
            ("max_open_risk_percent", self.max_open_risk_percent),
        ):
            if isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError(f"{name} deve ser numerico")
            try:
                finite = isfinite(float(value))
            except (OverflowError, TypeError, ValueError):
                finite = False
            if not finite or not 0 < value <= 100:
                raise ValueError(f"{name} deve estar em (0, 100]")
        for field_name in (
            "max_by_asset_class_percent", "max_by_sector_percent",
            "max_by_currency_percent", "max_by_factor_percent",
        ):
            raw = getattr(self, field_name)
            if not isinstance(raw, Mapping):
                raise ValueError(f"{field_name} deve ser um mapeamento")
            normalized = {}
            for key, value in raw.items():
                if not isinstance(key, str) or not key.strip():
                    raise ValueError(f"chave invalida em {field_name}")
                if isinstance(value, bool) or not isinstance(value, Real):
                    raise ValueError(f"limite invalido em {field_name}[{key}]")
                try:
                    number = float(value)
                except (OverflowError, TypeError, ValueError):
                    raise ValueError(f"limite nao-finito em {field_name}[{key}]") from None
                if not isfinite(number) or not 0 <= number <= 100:
                    raise ValueError(f"limite deve estar em [0, 100] em {field_name}[{key}]")
                normalized[key.strip().upper()] = number
            object.__setattr__(self, field_name, MappingProxyType(normalized))


@dataclass(frozen=True)
class PortfolioRiskReport:
    ok: bool
    violations: tuple
    position_count: int
    total_exposure: float
    open_risk: float | None
    group_exposures: tuple = ()

    def raise_if_violated(self) -> None:
        if not self.ok:
            raise RiskBlockedError(
                "; ".join(self.violations)
            )


class PortfolioRiskManager:
    """Checagem de limites de carteira sobre o motor legado.

    Somente LEITURA do engine; nunca escreve nem altera limites.
    """

    def __init__(self, limits: PortfolioLimits | None = None):
        self.limits = limits or PortfolioLimits()

    def check_snapshot(
        self,
        positions,
        equity: float,
        *,
        pending_opens: int = 0,
        pending_notional: float = 0.0,
        pending_symbol: str | None = None,
        pending_risk: float = 0.0,
        metadata_by_symbol: Mapping[str, Mapping] | None = None,
        account_id: str = "TRANSACTION_SNAPSHOT",
    ) -> PortfolioRiskReport:
        """Avalia um snapshot ja lido dentro da transacao do chamador.

        Nao abre outra conexao nem consulta estado mutavel. O SimulationEngine
        usa este metodo depois de BEGIN IMMEDIATE, garantindo que a decisao
        seja tomada sobre a mesma imagem SQLite que sera alterada.
        """
        if isinstance(positions, (str, bytes)) or not isinstance(positions, (list, tuple)):
            raise ValueError("positions deve ser uma lista/tupla de posicoes")
        if isinstance(equity, bool) or not isinstance(equity, Real):
            raise ValueError("equity deve ser numerico")
        try:
            equity_value = float(equity)
        except (OverflowError, TypeError, ValueError):
            raise ValueError("equity deve ser finito e positivo") from None
        if not isfinite(equity_value) or equity_value <= 0:
            raise ValueError("equity deve ser finito e positivo")

        class _SnapshotEngine:
            def list_open_positions(self):
                return list(positions)

            def get_account(self):
                return {
                    "account_id": account_id,
                    "equity_without_unrealized_pnl": equity_value,
                    "cash_balance": equity_value,
                }

            def get_open_risk_estimate(self):
                return None

        return self.check(
            _SnapshotEngine(),
            pending_opens=pending_opens,
            pending_notional=pending_notional,
            pending_symbol=pending_symbol,
            pending_risk=pending_risk,
            metadata_by_symbol=metadata_by_symbol,
        )

    def check(self, engine, pending_opens: int = 0,
              pending_notional: float = 0.0,
              pending_symbol: str | None = None,
              pending_risk: float = 0.0,
              metadata_by_symbol: Mapping[str, Mapping] | None = None
              ) -> PortfolioRiskReport:
        """Avalia limites incluindo uma abertura PENDENTE (pre-flight).

        `pending_*` representa a operacao que prestes a ocorrer: sem
        isso o pre-flight teria off-by-one no maximo de posicoes.
        """
        if (isinstance(pending_opens, bool)
                or not isinstance(pending_opens, int)
                or pending_opens < 0):
            raise ValueError("pending_opens deve ser inteiro >= 0")
        for name, value in (("pending_notional", pending_notional),
                            ("pending_risk", pending_risk)):
            if isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError(f"{name} deve ser numerico")
            try:
                finite = isfinite(float(value))
            except (OverflowError, TypeError, ValueError):
                finite = False
            if not finite or value < 0:
                raise ValueError(f"{name} deve ser finito e >= 0")
        if pending_notional > 0 and (
            not isinstance(pending_symbol, str) or not pending_symbol.strip()
        ):
            raise ValueError("pending_symbol obrigatorio com notional pendente")

        calculator = ExposureCalculator(engine)
        report = calculator.report()
        account = engine.get_account()
        # legado expoe equity/craw_balance; fakes antigos usam "balance"
        balance = account.get("equity_without_unrealized_pnl")
        if balance is None:
            balance = account.get("cash_balance")
        if balance is None:
            balance = account.get("balance", 0.0)
        if isinstance(balance, bool) or not isinstance(balance, Real):
            raise ValueError("saldo da conta invalido para risco de portfolio")
        try:
            balance = float(balance)
        except (OverflowError, TypeError, ValueError):
            raise ValueError("saldo da conta nao-finito") from None
        if not isfinite(balance) or balance <= 0:
            raise ValueError("saldo da conta deve ser positivo e finito")
        violations: list = []

        effective_count = report.position_count + int(pending_opens)
        if effective_count > self.limits.max_open_positions:
            violations.append(
                "MAX_POSICOES: "
                f"{effective_count} > "
                f"{self.limits.max_open_positions}"
            )

        # concentracao em NOTIONAIS (inclui a abertura pendente)
        from investai_risk.exposure import _finite_field, _symbol_of

        notionals: dict = {}
        for position in engine.list_open_positions():
            notional = abs(
                _finite_field(position, "entry_price")
                * _finite_field(position, "quantity")
            )
            symbol = _symbol_of(position)
            if (not isfinite(notional) or not isinstance(symbol, str)
                    or not symbol.strip()):
                raise ValueError("posicao invalida para concentracao")
            notionals[symbol] = notionals.get(symbol, 0.0) + notional
        if pending_notional > 0 and pending_symbol:
            notionals[pending_symbol] = (
                notionals.get(pending_symbol, 0.0) + pending_notional
            )
        total_pending = sum(notionals.values())
        if not isfinite(total_pending):
            raise ValueError("exposicao total nao-finita")
        for symbol, notional in notionals.items():
            percent = (
                notional / total_pending * 100.0
                if total_pending > 0
                else 0.0
            )
            if percent > self.limits.max_concentration_percent:
                violations.append(
                    f"CONCENTRACAO[{symbol}]: "
                    f"{percent:.2f}% > "
                    f"{self.limits.max_concentration_percent}%"
                )

        # Concentracao por classe/setor/moeda/fator exige metadados explicitos.
        # Sem metadado nao inferimos exposicao: falhamos fechado quando o limite
        # correspondente foi configurado. Fatores usam beta absoluto ponderado
        # pelo notional, dividido pelo notional total da carteira.
        dimension_limits = {
            "asset_class": self.limits.max_by_asset_class_percent,
            "sector": self.limits.max_by_sector_percent,
            "currency": self.limits.max_by_currency_percent,
            "factor": self.limits.max_by_factor_percent,
        }
        group_totals = {dimension: {} for dimension, limits in dimension_limits.items()
                        if limits}
        group_exposures = []
        if group_totals:
            all_positions = list(engine.list_open_positions())
            if pending_notional > 0:
                all_positions.append({
                    "asset": pending_symbol, "entry_price": pending_notional,
                    "quantity": 1.0,
                })
            normalized_metadata = {}
            if metadata_by_symbol is not None:
                if not isinstance(metadata_by_symbol, Mapping):
                    raise ValueError("metadata_by_symbol deve ser um mapeamento")
                for raw_symbol, metadata_value in metadata_by_symbol.items():
                    if not isinstance(raw_symbol, str) or not raw_symbol.strip():
                        raise ValueError("chave de simbolo invalida em metadata_by_symbol")
                    key = raw_symbol.strip().upper()
                    if key in normalized_metadata:
                        raise ValueError(f"metadado duplicado para simbolo {key}")
                    normalized_metadata[key] = metadata_value
            if all_positions and metadata_by_symbol is None:
                raise ValueError("metadata_by_symbol obrigatorio para limites por grupo")
            for position in all_positions:
                raw_symbol = _symbol_of(position)
                symbol = raw_symbol.strip().upper() if isinstance(raw_symbol, str) else raw_symbol
                metadata = normalized_metadata.get(symbol)
                if not isinstance(metadata, Mapping):
                    violations.append(f"METADADO_AUSENTE[{symbol}]")
                    continue
                notional = abs(
                    _finite_field(position, "entry_price")
                    * _finite_field(position, "quantity")
                )
                for dimension, limits in dimension_limits.items():
                    if not limits:
                        continue
                    if dimension == "factor":
                        factors = metadata.get("factors")
                        if not isinstance(factors, Mapping):
                            violations.append(f"METADADO_AUSENTE[{symbol}]:factors")
                            continue
                        for factor, maximum in limits.items():
                            if factor not in factors:
                                violations.append(
                                    f"METADADO_AUSENTE[{symbol}]:factor[{factor}]"
                                )
                                continue
                            loading = factors[factor]
                            if isinstance(loading, bool) or not isinstance(loading, Real):
                                raise ValueError(f"loading de fator invalido: {symbol}/{factor}")
                            try:
                                loading = float(loading)
                            except (OverflowError, TypeError, ValueError):
                                raise ValueError(f"loading nao-finito: {symbol}/{factor}") from None
                            if not isfinite(loading):
                                raise ValueError(f"loading nao-finito: {symbol}/{factor}")
                            group_totals[dimension][factor] = (
                                group_totals[dimension].get(factor, 0.0)
                                + notional * abs(loading)
                            )
                    else:
                        raw_value = metadata.get(dimension)
                        if not isinstance(raw_value, str) or not raw_value.strip():
                            violations.append(f"METADADO_AUSENTE[{symbol}]:{dimension}")
                            continue
                        group = raw_value.strip().upper()
                        if group not in limits:
                            violations.append(
                                f"LIMITE_AUSENTE[{dimension.upper()}:{group}]"
                            )
                            continue
                        group_totals[dimension][group] = (
                            group_totals[dimension].get(group, 0.0) + notional
                        )

            for dimension, totals in group_totals.items():
                limits = dimension_limits[dimension]
                for group, exposure in sorted(totals.items()):
                    percent = exposure / total_pending * 100.0 if total_pending else 0.0
                    if not isfinite(percent):
                        raise ValueError(f"exposicao de grupo nao-finita: {dimension}/{group}")
                    group_exposures.append((dimension, group, percent))
                    maximum = limits.get(group)
                    if maximum is not None and percent > maximum:
                        violations.append(
                            f"CONCENTRACAO_{dimension.upper()}[{group}]: "
                            f"{percent:.2f}% > {maximum:.2f}%"
                        )

        open_risk = (
            report.open_risk + float(pending_risk)
            if report.open_risk is not None else None
        )
        if open_risk is not None and not isfinite(open_risk):
            raise ValueError("risco aberto agregado nao-finito")
        if open_risk is None and report.position_count > 0:
            violations.append("RISCO_ABERTO_INDETERMINADO")
        if open_risk is not None:
            risk_percent = open_risk / balance * 100.0
            if risk_percent > self.limits.max_open_risk_percent:
                violations.append(
                    f"RISCO_ABERTO: {risk_percent:.3f}% > "
                    f"{self.limits.max_open_risk_percent}%"
                )

        unprotected = calculator.unprotected_positions()
        if unprotected:
            from investai_risk.exposure import _symbol_of

            violations.append(
                "POSICAO_SEM_STOP: "
                + ", ".join(str(_symbol_of(p))
                            for p in unprotected)
            )

        return PortfolioRiskReport(
            ok=not violations,
            violations=tuple(violations),
            position_count=effective_count,
            total_exposure=total_pending,
            open_risk=open_risk,
            group_exposures=tuple(group_exposures),
        )

    def require_no_violations(self, engine, pending_opens: int = 0,
                              pending_notional: float = 0.0,
                              pending_symbol: str | None = None,
                              pending_risk: float = 0.0,
                              metadata_by_symbol: Mapping[str, Mapping] | None = None
                              ) -> PortfolioRiskReport:
        """Levanta RiskBlockedError se houver qualquer violacao."""
        report = self.check(
            engine,
            pending_opens=pending_opens,
            pending_notional=pending_notional,
            pending_symbol=pending_symbol,
            pending_risk=pending_risk,
            metadata_by_symbol=metadata_by_symbol,
        )
        report.raise_if_violated()
        return report
