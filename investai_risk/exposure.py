"""Exposicao agregada de contas SIMULADAS (somente leitura).

Este modulo e REPORTAGEM: quem ENFORCA limites de exposicao continua
sendo o SimulationEngine legado (risk_account em open_position). Aqui
nada e bloqueado nem alterado — evita duplicacao de responsabilidades.
"""

from dataclasses import dataclass


def _field(item, name: str):
    """Le um campo de position (dict do legado OU objeto fake)."""
    if isinstance(item, dict):
        return item.get(name)
    return getattr(item, name, None)


def _symbol_of(item) -> str | None:
    """Legado usa 'asset'; fakes usam 'symbol' — aceita os dois."""
    value = _field(item, "symbol")
    if value is None:
        value = _field(item, "asset")
    return value


@dataclass(frozen=True)
class ExposureReport:
    """Retrato da exposicao atual de uma conta simulada."""

    account_id: str
    position_count: int
    total_exposure: float  # soma dos notionais de entrada
    largest_position: float
    symbols: tuple
    open_risk: float | None  # risco-ate-stop total (PR #1), se existir


class ExposureCalculator:
    """Calcula exposicao a partir do motor legado (duck-typed)."""

    def __init__(self, engine):
        """`engine` precisa expor list_open_positions() e get_account().

        Aceita tambem qualquer objeto com os mesmos metodos (fakes de
        teste, versao do PR #1, etc.) — nenhum isinstance especifico.
        """
        for method in ("list_open_positions", "get_account"):
            if not callable(getattr(engine, method, None)):
                raise ValueError(
                    f"engine sem o contrato esperado: falta {method}()"
                )
        self.engine = engine

    def report(self, account_id: str | None = None) -> ExposureReport:
        account = self.engine.get_account()
        positions = self.engine.list_open_positions()
        notionals = [
            abs(float(_field(p, "entry_price"))
                * float(_field(p, "quantity")))
            for p in positions
        ]
        symbols = tuple(
            sorted({_symbol_of(p) for p in positions})
        )

        open_risk = None
        estimator = getattr(self.engine, "get_open_risk_estimate", None)
        if callable(estimator):
            # Extensao do candidato do PR #1 — ausente na main.
            try:
                open_risk = float(estimator())
            except Exception:
                open_risk = None

        # identidade: engine.account_id (legado) ou conta do relatorio
        if account_id is None:
            account_id = (
                getattr(self.engine, "account_id", None)
                or account.get("account_id")
                or account.get("name")
            )

        return ExposureReport(
            account_id=account_id,
            position_count=len(positions),
            total_exposure=sum(notionals),
            largest_position=max(notionals, default=0.0),
            symbols=symbols,
            open_risk=open_risk,
        )

    def concentration_by_symbol(self) -> dict:
        """{simbolo: fracao 0..1 da exposicao total}."""
        positions = self.engine.list_open_positions()
        totals: dict = {}
        for position in positions:
            notional = abs(float(_field(position, "entry_price"))
                           * float(_field(position, "quantity")))
            symbol = _symbol_of(position)
            totals[symbol] = totals.get(symbol, 0.0) + notional
        total = sum(totals.values())
        if total <= 0:
            return {symbol: 0.0 for symbol in totals}
        return {symbol: value / total for symbol, value in totals.items()}

    def unprotected_positions(self) -> list:
        """Posicoes ABERTAS sem stop (alerta de risco — nao bloqueia)."""
        return [
            position
            for position in self.engine.list_open_positions()
            if _field(position, "stop_price") is None
        ]
