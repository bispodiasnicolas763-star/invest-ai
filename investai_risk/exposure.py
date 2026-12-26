"""Exposicao agregada de contas SIMULADAS (somente leitura).

Este modulo e REPORTAGEM: quem ENFORCA limites de exposicao continua
sendo o SimulationEngine legado (risk_account em open_position). Aqui
nada e bloqueado nem alterado — evita duplicacao de responsabilidades.
"""

from dataclasses import dataclass
from collections.abc import Mapping
from math import isfinite
from numbers import Real


def _field(item, name: str):
    """Le um campo de position (dict do legado OU objeto fake)."""
    if isinstance(item, Mapping):
        return item.get(name)
    return getattr(item, name, None)


def _finite_field(item, name: str) -> float:
    value = _field(item, name)
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"posicao com campo {name} invalido")
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"posicao com campo {name} nao-finito") from None
    if not isfinite(number):
        raise ValueError(f"posicao com campo {name} nao-finito")
    return number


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
        notionals = []
        symbols_set = set()
        for position in positions:
            entry = _finite_field(position, "entry_price")
            quantity = _finite_field(position, "quantity")
            notional = abs(entry * quantity)
            if not isfinite(notional):
                raise ValueError("notional da posicao excede faixa numerica")
            symbol = _symbol_of(position)
            if not isinstance(symbol, str) or not symbol.strip():
                raise ValueError("posicao com simbolo invalido")
            notionals.append(notional)
            symbols_set.add(symbol)
        total_exposure = sum(notionals)
        if not isfinite(total_exposure):
            raise ValueError("exposicao agregada excede faixa numerica")
        symbols = tuple(sorted(symbols_set))

        open_risk = None
        estimator = getattr(self.engine, "get_open_risk_estimate", None)
        if callable(estimator):
            # Extensao opcional do PR #1; valor None/invalido cai no
            # calculo local, sem transformar ausencia de dado em risco zero.
            try:
                candidate = estimator()
                if candidate is not None:
                    candidate = float(candidate)
                    if isfinite(candidate) and candidate >= 0:
                        open_risk = candidate
            except Exception:
                open_risk = None

        if open_risk is None:
            if not positions:
                open_risk = 0.0
            else:
                derived = []
                try:
                    for position in positions:
                        stop = _field(position, "stop_price")
                        if stop is None:
                            raise ValueError("posicao sem stop")
                        entry = _finite_field(position, "entry_price")
                        stop = _finite_field(position, "stop_price")
                        quantity = _finite_field(position, "quantity")
                        if entry <= 0 or stop <= 0 or quantity <= 0:
                            raise ValueError("preco/quantidade nao positivos")
                        risk = abs(entry - stop) * quantity
                        if not isfinite(risk):
                            raise ValueError("risco individual nao-finito")
                        derived.append(risk)
                    open_risk = sum(derived)
                    if not isfinite(open_risk):
                        open_risk = None
                except (TypeError, ValueError, OverflowError):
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
            total_exposure=total_exposure,
            largest_position=max(notionals, default=0.0),
            symbols=symbols,
            open_risk=open_risk,
        )

    def concentration_by_symbol(self) -> dict:
        """{simbolo: fracao 0..1 da exposicao total}."""
        positions = self.engine.list_open_positions()
        totals: dict = {}
        for position in positions:
            notional = abs(_finite_field(position, "entry_price")
                           * _finite_field(position, "quantity"))
            if not isfinite(notional):
                raise ValueError("notional da posicao nao-finito")
            symbol = _symbol_of(position)
            if not isinstance(symbol, str) or not symbol.strip():
                raise ValueError("posicao com simbolo invalido")
            totals[symbol] = totals.get(symbol, 0.0) + notional
        total = sum(totals.values())
        if not isfinite(total):
            raise ValueError("exposicao agregada nao-finita")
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
