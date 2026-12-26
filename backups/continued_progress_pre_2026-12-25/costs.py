"""Custos e premissas de execucao (declarados, testaveis, imutaveis).

Premissas padrao alinhadas ao SimulationEngine legado:
- taxa 0.1% por lado (0.001) e slippage 0.05% (0.0005).
Esses valores sao DEFAULTS DO BACKTEST; o motor de simulacao legado
possui os proprios e nao importa este modulo (sem duplicacao de
responsabilidades — este modulo modela custos, nao executa).
"""

from dataclasses import dataclass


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
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"{name} deve ser >= 0")
        if self.maker_fee >= 0.1 or self.taker_fee >= 0.1:
            raise ValueError("taxa >= 10% indica erro de configuracao")
        if self.slippage >= 0.1:
            raise ValueError("slippage >= 10% indica erro de configuracao")

    def fee(self, notional: float, *, aggressive: bool = False) -> float:
        """Taxa cobrada sobre o valor negociado (abs do notional)."""
        rate = self.taker_fee if aggressive else self.maker_fee
        return max(self.min_fee, abs(notional) * rate)

    def slippage_cost(self, notional: float) -> float:
        """Custo estimado de slippage sobre o valor negociado."""
        return abs(notional) * self.slippage

    def round_trip_cost(self, notional: float, *, aggressive: bool = False
                        ) -> float:
        """Custo total estimado de ida e volta (2 taxas + 2 slippages)."""
        one_way_fee = self.fee(notional, aggressive=aggressive)
        one_way_slip = self.slippage_cost(notional)
        return 2 * (one_way_fee + one_way_slip)

    def effective_buy_price(self, price: float) -> float:
        """Preco de compra considerando slippage a favor do mercado."""
        return price * (1 + self.slippage)

    def effective_sell_price(self, price: float) -> float:
        """Preco de venda considerando slippage contra o investidor."""
        return price * (1 - self.slippage)

    def to_dict(self) -> dict:
        return {
            "maker_fee": self.maker_fee,
            "taker_fee": self.taker_fee,
            "slippage": self.slippage,
            "min_fee": self.min_fee,
        }
