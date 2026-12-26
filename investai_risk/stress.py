"""Stress testing deterministico de carteiras simuladas.

Aplica choques percentuais por simbolo (ou '*' como fallback) ao valor
nocional de cada posicao. O resultado e um cenario linear de primeira
ordem: nao modela convexidade, opcoes, liquidacao, funding ou slippage.
Somente leitura; nao altera posicoes nem autoriza operacoes.
"""

from dataclasses import dataclass
from math import isfinite
from numbers import Real
from collections.abc import Mapping, Sequence


def _finite_number(value, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{field} deve ser numerico")
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{field} deve ser finito") from None
    if not isfinite(number):
        raise ValueError(f"{field} deve ser finito")
    return number


def _get(position, field):
    if isinstance(position, Mapping):
        return position.get(field)
    return getattr(position, field, None)


@dataclass(frozen=True)
class StressResult:
    scenario: str
    pnl: float
    pnl_percent_of_capital: float
    stressed_equity: float
    capital_breached: bool
    symbol_pnl: tuple[tuple[str, float], ...]


@dataclass(frozen=True)
class StressReport:
    capital: float
    position_count: int
    results: tuple[StressResult, ...]


class PortfolioStressTester:
    """Avalia cenarios hipoteticos em uma carteira ja aberta.

    `scenarios` tem o formato `{nome: {"BTCUSDT": -0.2, "*": 0.05}}`.
    Os choques sao retornos decimais: -0.2 significa queda de 20%.
    Cada simbolo precisa de choque proprio ou fallback '*'; ausencia nao
    e interpretada silenciosamente como retorno zero.
    """

    def run(self, positions: Sequence, scenarios: Mapping[str, Mapping],
            capital: Real) -> StressReport:
        capital_value = _finite_number(capital, "capital")
        if capital_value <= 0:
            raise ValueError("capital deve ser positivo")
        if isinstance(positions, (str, bytes)) or not isinstance(positions, Sequence):
            raise ValueError("positions deve ser uma sequencia")
        if not isinstance(scenarios, Mapping) or not scenarios:
            raise ValueError("scenarios deve ser um mapeamento nao vazio")

        normalized_positions = []
        for index, position in enumerate(positions):
            symbol = _get(position, "symbol")
            if symbol is None:
                symbol = _get(position, "asset")
            if not isinstance(symbol, str) or not symbol.strip():
                raise ValueError(f"positions[{index}].symbol invalido")
            symbol = symbol.strip().upper()
            side = _get(position, "side")
            if not isinstance(side, str) or side.strip().upper() not in ("LONG", "SHORT"):
                raise ValueError(f"positions[{index}].side invalido")
            side = side.strip().upper()
            entry = _finite_number(_get(position, "entry_price"), f"positions[{index}].entry_price")
            quantity = _finite_number(_get(position, "quantity"), f"positions[{index}].quantity")
            if entry <= 0 or quantity <= 0:
                raise ValueError(f"positions[{index}] exige preco e quantidade positivos")
            notional = entry * quantity
            if not isfinite(notional):
                raise ValueError(f"positions[{index}] notional excede faixa numerica")
            normalized_positions.append((symbol, side, entry, quantity, notional))

        results = []
        for name, shocks in scenarios.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError("nome de cenario invalido")
            if not isinstance(shocks, Mapping) or not shocks:
                raise ValueError(f"cenario {name!r} deve conter choques")
            shock_map = {}
            for raw_symbol, raw_shock in shocks.items():
                if not isinstance(raw_symbol, str) or not raw_symbol.strip():
                    raise ValueError(f"simbolo invalido no cenario {name!r}")
                symbol = raw_symbol.strip().upper()
                if symbol in shock_map:
                    raise ValueError(f"simbolo duplicado no cenario {name!r}: {symbol}")
                shock = _finite_number(raw_shock, f"choque[{symbol}]")
                if shock < -1.0:
                    raise ValueError("choque nao pode eliminar mais de 100% do preco")
                shock_map[symbol] = shock

            by_symbol = {}
            for symbol, side, entry, quantity, notional in normalized_positions:
                if symbol in shock_map:
                    shock = shock_map[symbol]
                elif "*" in shock_map:
                    shock = shock_map["*"]
                else:
                    raise ValueError(
                        f"cenario {name!r} sem choque para {symbol} e sem fallback '*'")
                signed = 1.0 if side == "LONG" else -1.0
                pnl = signed * notional * shock
                if not isfinite(pnl):
                    raise ValueError(f"PnL de {symbol} excede faixa numerica")
                by_symbol[symbol] = by_symbol.get(symbol, 0.0) + pnl
                if not isfinite(by_symbol[symbol]):
                    raise ValueError("PnL agregado por simbolo excede faixa numerica")
            total_pnl = sum(by_symbol.values())
            equity = capital_value + total_pnl
            pnl_pct = total_pnl / capital_value * 100.0
            if not all(isfinite(v) for v in (total_pnl, equity, pnl_pct)):
                raise ValueError("resultado agregado do stress excede faixa numerica")
            results.append(StressResult(
                scenario=name.strip(),
                pnl=total_pnl,
                pnl_percent_of_capital=pnl_pct,
                stressed_equity=equity,
                capital_breached=equity <= 0,
                symbol_pnl=tuple(sorted(by_symbol.items())),
            ))
        return StressReport(capital_value, len(normalized_positions), tuple(results))
