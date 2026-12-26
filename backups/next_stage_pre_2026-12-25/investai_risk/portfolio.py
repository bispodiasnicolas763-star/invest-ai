"""Limites de PORTFOLIO (camada nova, acima do gate por operacao).

O SimulationEngine legado ja bloqueia por exposicao total (20%) e
risco-por-operacao (1%). Este modulo ADICIONA limites de carteira que o
legado nao possui: maximo de posicoes abertas e concentracao por
simbolo. A violacao gera RiskBlockedError — a MESMA classe legada
(importada, nao redefinida) — e o gate continua sendo o arbitro final.
"""

from dataclasses import dataclass
from math import isfinite
from numbers import Real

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


@dataclass(frozen=True)
class PortfolioRiskReport:
    ok: bool
    violations: tuple
    position_count: int
    total_exposure: float
    open_risk: float | None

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

    def check(self, engine, pending_opens: int = 0,
              pending_notional: float = 0.0,
              pending_symbol: str | None = None,
              pending_risk: float = 0.0) -> PortfolioRiskReport:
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
        )

    def require_no_violations(self, engine, pending_opens: int = 0,
                              pending_notional: float = 0.0,
                              pending_symbol: str | None = None,
                              pending_risk: float = 0.0
                              ) -> PortfolioRiskReport:
        """Levanta RiskBlockedError se houver qualquer violacao."""
        report = self.check(
            engine,
            pending_opens=pending_opens,
            pending_notional=pending_notional,
            pending_symbol=pending_symbol,
            pending_risk=pending_risk,
        )
        report.raise_if_violated()
        return report
