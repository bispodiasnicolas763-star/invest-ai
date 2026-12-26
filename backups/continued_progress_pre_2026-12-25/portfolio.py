"""Limites de PORTFOLIO (camada nova, acima do gate por operacao).

O SimulationEngine legado ja bloqueia por exposicao total (20%) e
risco-por-operacao (1%). Este modulo ADICIONA limites de carteira que o
legado nao possui: maximo de posicoes abertas e concentracao por
simbolo. A violacao gera RiskBlockedError — a MESMA classe legada
(importada, nao redefinida) — e o gate continua sendo o arbitro final.
"""

from dataclasses import dataclass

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
        if self.max_open_positions < 1:
            raise ValueError("max_open_positions deve ser >= 1")
        if not 0 < self.max_concentration_percent <= 100:
            raise ValueError("max_concentration_percent em (0, 100]")
        if not 0 < self.max_open_risk_percent <= 100:
            raise ValueError("max_open_risk_percent em (0, 100]")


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
              pending_symbol: str | None = None) -> PortfolioRiskReport:
        """Avalia limites incluindo uma abertura PENDENTE (pre-flight).

        `pending_*` representa a operacao que prestes a ocorrer: sem
        isso o pre-flight teria off-by-one no maximo de posicoes.
        """
        calculator = ExposureCalculator(engine)
        report = calculator.report()
        account = engine.get_account()
        # legado expoe equity/craw_balance; fakes antigos usam "balance"
        balance = account.get("equity_without_unrealized_pnl")
        if balance is None:
            balance = account.get("cash_balance")
        if balance is None:
            balance = account.get("balance", 0.0)
        balance = float(balance or 0.0)
        violations: list = []

        effective_count = report.position_count + int(pending_opens)
        if effective_count > self.limits.max_open_positions:
            violations.append(
                "MAX_POSICOES: "
                f"{effective_count} > "
                f"{self.limits.max_open_positions}"
            )

        # concentracao em NOTIONAIS (inclui a abertura pendente)
        from investai_risk.exposure import _field, _symbol_of

        notionals: dict = {}
        for position in engine.list_open_positions():
            notional = abs(
                float(_field(position, "entry_price"))
                * float(_field(position, "quantity"))
            )
            symbol = _symbol_of(position)
            notionals[symbol] = notionals.get(symbol, 0.0) + notional
        if pending_notional > 0 and pending_symbol:
            notionals[pending_symbol] = (
                notionals.get(pending_symbol, 0.0) + pending_notional
            )
        total_pending = sum(notionals.values())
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

        open_risk = report.open_risk
        if open_risk is not None and balance > 0:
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
                              pending_symbol: str | None = None
                              ) -> PortfolioRiskReport:
        """Levanta RiskBlockedError se houver qualquer violacao."""
        report = self.check(
            engine,
            pending_opens=pending_opens,
            pending_notional=pending_notional,
            pending_symbol=pending_symbol,
        )
        report.raise_if_violated()
        return report
