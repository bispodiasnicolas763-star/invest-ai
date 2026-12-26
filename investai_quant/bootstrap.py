"""Bootstrap historico em blocos para analise de risco de estrategias.

Reamostra retornos historicos observados; nao e previsao, nao estima
causalidade e nao substitui validacao fora da amostra. O block bootstrap
preserva parcialmente dependencias locais dentro de cada bloco.
"""

from dataclasses import dataclass
from math import isfinite
from numbers import Real
import random
from collections.abc import Sequence


def _number(value, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{field} deve ser numerico")
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{field} deve ser finito") from None
    if not isfinite(result):
        raise ValueError(f"{field} deve ser finito")
    return result


def _quantile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * probability
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


@dataclass(frozen=True)
class BootstrapReport:
    simulations: int
    horizon: int
    block_size: int
    seed: int
    confidence_level: float
    terminal_equity: tuple[float, ...]
    terminal_return_percent: tuple[float, ...]
    max_drawdown_percent: tuple[float, ...]
    return_p05_percent: float
    return_median_percent: float
    return_p95_percent: float
    value_at_risk_percent: float
    conditional_value_at_risk_percent: float
    max_drawdown_p95_percent: float


class BlockBootstrap:
    """Reamostragem deterministica de retornos simples com blocos circulares."""

    def run(
        self,
        historical_returns: Sequence,
        *,
        simulations: int = 1000,
        horizon: int | None = None,
        block_size: int = 1,
        seed: int = 42,
        confidence_level: float = 0.95,
        initial_equity: float = 1.0,
    ) -> BootstrapReport:
        if isinstance(historical_returns, (str, bytes)) or not isinstance(historical_returns, Sequence):
            raise ValueError("historical_returns deve ser uma sequencia")
        returns = [_number(value, f"historical_returns[{i}]")
                   for i, value in enumerate(historical_returns)]
        if not returns:
            raise ValueError("historical_returns nao pode ser vazio")
        if any(value <= -1.0 for value in returns):
            raise ValueError("retorno por periodo deve ser maior que -100%")
        for name, value in (("simulations", simulations), ("block_size", block_size)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} deve ser inteiro positivo")
        if simulations > 100_000:
            raise ValueError("simulations excede limite operacional de 100000")
        if horizon is None:
            horizon = len(returns)
        if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon <= 0:
            raise ValueError("horizon deve ser inteiro positivo")
        if simulations * horizon > 1_000_000:
            raise ValueError("simulations x horizon excede 1000000 pontos")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ValueError("seed deve ser inteiro")
        confidence = _number(confidence_level, "confidence_level")
        if not 0.5 < confidence < 1.0:
            raise ValueError("confidence_level deve estar em (0.5, 1)")
        equity0 = _number(initial_equity, "initial_equity")
        if equity0 <= 0:
            raise ValueError("initial_equity deve ser positivo")

        rng = random.Random(seed)
        terminal_equity = []
        terminal_returns = []
        drawdowns = []
        tail_size = 1.0 - confidence

        for _ in range(simulations):
            equity = equity0
            peak = equity0
            max_drawdown = 0.0
            consumed = 0
            while consumed < horizon:
                start = rng.randrange(len(returns))
                take = min(block_size, horizon - consumed)
                for offset in range(take):
                    sample = returns[(start + offset) % len(returns)]
                    equity *= 1.0 + sample
                    if not isfinite(equity):
                        raise ValueError("equity simulada excede faixa numerica")
                    peak = max(peak, equity)
                    drawdown = (peak - equity) / peak if peak > 0 else 0.0
                    max_drawdown = max(max_drawdown, drawdown)
                consumed += take
            total_return = equity / equity0 - 1.0
            if not isfinite(total_return):
                raise ValueError("retorno terminal nao-finito")
            terminal_equity.append(equity)
            terminal_returns.append(total_return * 100.0)
            drawdowns.append(max_drawdown * 100.0)

        quantile_tail = _quantile(terminal_returns, tail_size)
        tail = [value for value in terminal_returns if value <= quantile_tail]
        tail_loss = sum(max(0.0, -value) for value in tail) / len(tail)
        return BootstrapReport(
            simulations=simulations,
            horizon=horizon,
            block_size=block_size,
            seed=seed,
            confidence_level=confidence,
            terminal_equity=tuple(terminal_equity),
            terminal_return_percent=tuple(terminal_returns),
            max_drawdown_percent=tuple(drawdowns),
            return_p05_percent=_quantile(terminal_returns, 0.05),
            return_median_percent=_quantile(terminal_returns, 0.5),
            return_p95_percent=_quantile(terminal_returns, 0.95),
            value_at_risk_percent=max(0.0, -quantile_tail),
            conditional_value_at_risk_percent=tail_loss,
            max_drawdown_p95_percent=_quantile(drawdowns, 0.95),
        )
