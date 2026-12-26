"""Custos e premissas de execucao (declarados, testaveis, imutaveis).

Premissas padrao alinhadas ao SimulationEngine legado: taxa de 0.1%
por lado e slippage de 0.05%. Sao defaults de backtest, nao tarifas
universais de corretora; devem ser ajustados por mercado/venue.
"""

from dataclasses import dataclass
from math import isfinite
from numbers import Real


def _finite_number(name: str, value) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} deve ser numerico e finito")
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{name} deve ser numerico e finito") from None
    if not isfinite(number):
        raise ValueError(f"{name} deve ser numerico e finito")
    return number


@dataclass(frozen=True)
class CostModel:
    """Modelo de custos por operacao (taxa + slippage)."""

    maker_fee: float = 0.001
    taker_fee: float = 0.001
    slippage: float = 0.0005
    min_fee: float = 0.0

    def __post_init__(self):
        self.validate()

    def validate(self) -> None:
        for name in ("maker_fee", "taker_fee", "slippage", "min_fee"):
            value = _finite_number(name, getattr(self, name))
            if value < 0:
                raise ValueError(f"{name} deve ser >= 0")
        if self.maker_fee >= 0.1 or self.taker_fee >= 0.1:
            raise ValueError("taxa >= 10% indica erro de configuracao")
        if self.slippage >= 0.1:
            raise ValueError("slippage >= 10% indica erro de configuracao")

    def fee(self, notional: float, *, aggressive: bool = False) -> float:
        """Taxa sobre valor negociado; aggressive usa taker fee."""
        value = abs(_finite_number("notional", notional))
        rate = self.taker_fee if aggressive else self.maker_fee
        return max(self.min_fee, value * rate)

    def slippage_cost(self, notional: float) -> float:
        return abs(_finite_number("notional", notional)) * self.slippage

    def round_trip_cost(self, notional: float, *, aggressive: bool = False
                        ) -> float:
        one_way_fee = self.fee(notional, aggressive=aggressive)
        one_way_slip = self.slippage_cost(notional)
        return 2 * (one_way_fee + one_way_slip)

    def effective_buy_price(self, price: float) -> float:
        """Preco de compra considerando slippage contra o investidor."""
        value = _finite_number("price", price)
        if value <= 0:
            raise ValueError("price deve ser positivo e finito")
        return value * (1 + self.slippage)

    def effective_sell_price(self, price: float) -> float:
        """Preco de venda considerando slippage contra o investidor."""
        value = _finite_number("price", price)
        if value <= 0:
            raise ValueError("price deve ser positivo e finito")
        return value * (1 - self.slippage)

    def to_dict(self) -> dict:
        return {
            "maker_fee": self.maker_fee,
            "taker_fee": self.taker_fee,
            "slippage": self.slippage,
            "min_fee": self.min_fee,
        }
