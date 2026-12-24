"""Metricas de performance de backtest (puras, sem estado).

Todas as funcoes aceitam listas simples e retornam floats; `None` indica
metrica nao calculavel (ex.: profit factor sem trades de perda) — nunca
inventamos valor.
"""

from math import sqrt


def total_return(final_equity: float, initial_cash: float) -> float:
    if initial_cash <= 0:
        raise ValueError("initial_cash deve ser > 0")
    return (final_equity - initial_cash) / initial_cash


def cagr(final_equity: float, initial_cash: float, years: float) -> float | None:
    if years <= 0 or initial_cash <= 0 or final_equity <= 0:
        return None
    try:
        return (final_equity / initial_cash) ** (1.0 / years) - 1.0
    except OverflowError:
        # periodos minusculos explodem a potencia: metrica nao aplicavel
        return None


def max_drawdown(equity: list) -> dict:
    """Maior queda pico->fundo da curva de equity (em percentual)."""
    if not equity:
        return {"percent": 0.0, "peak_index": None, "trough_index": None}
    peak = equity[0]
    peak_index = 0
    worst = 0.0
    worst_peak = 0
    worst_trough = 0
    for i, value in enumerate(equity):
        if value > peak:
            peak = value
            peak_index = i
        if peak > 0:
            drawdown = (peak - value) / peak
            if drawdown > worst:
                worst = drawdown
                worst_peak = peak_index
                worst_trough = i
    return {
        "percent": worst * 100.0,
        "peak_index": worst_peak,
        "trough_index": worst_trough,
    }


def returns_from_equity(equity: list) -> list:
    out = []
    for prev, curr in zip(equity, equity[1:]):
        if prev == 0:
            out.append(0.0)
        else:
            out.append((curr - prev) / prev)
    return out


def _mean(values: list) -> float:
    return sum(values) / len(values) if values else 0.0


def _std(values: list) -> float:
    if len(values) < 2:
        return 0.0
    mean = _mean(values)
    var = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    return sqrt(var)


def sharpe_ratio(returns: list, bars_per_year: int,
                 risk_free: float = 0.0) -> float | None:
    """Sharpe anualizado a partir de retornos por barra."""
    if not returns:
        return None
    excess = [r - risk_free / bars_per_year for r in returns]
    deviation = _std(excess)
    if deviation <= 1e-12:  # tolerancia: series constantes (FP exato)
        return 0.0
    return _mean(excess) / deviation * sqrt(bars_per_year)


def sortino_ratio(returns: list, bars_per_year: int,
                  risk_free: float = 0.0) -> float | None:
    """Sortino anualizado (penaliza apenas downside deviation)."""
    if not returns:
        return None
    excess = [r - risk_free / bars_per_year for r in returns]
    downside = [min(r, 0.0) for r in excess]
    if not downside or all(r == 0 for r in downside):
        return None  # sem downside = nao calculavel (nao inventa inf)
    mean_excess = _mean(excess)
    down_dev = sqrt(sum(r ** 2 for r in downside) / len(downside))
    if down_dev == 0:
        return None
    return mean_excess / down_dev * sqrt(bars_per_year)


def annualized_volatility(returns: list, bars_per_year: int) -> float | None:
    if not returns:
        return None
    return _std(returns) * sqrt(bars_per_year)


def profit_factor(trades: list) -> float | None:
    """Gross profit / gross loss; None quando nao ha perdas."""
    wins = sum(t.net_pnl for t in trades if t.net_pnl > 0)
    losses = sum(t.net_pnl for t in trades if t.net_pnl < 0)
    if losses == 0:
        return None if wins > 0 else None
    return wins / abs(losses)


def win_rate(trades: list) -> float | None:
    if not trades:
        return None
    wins = sum(1 for t in trades if t.net_pnl > 0)
    return wins / len(trades)


def expectancy(trades: list) -> float | None:
    """PnL medio por trade."""
    if not trades:
        return None
    return sum(t.net_pnl for t in trades) / len(trades)


def bars_per_year_ms(step_ms: int) -> int:
    """Barras por ano para um timeframe em milissegundos."""
    if step_ms <= 0:
        raise ValueError("step_ms deve ser > 0")
    return round(365 * 24 * 3600 * 1000 / step_ms)


def compute_metrics(trades: list, equity_curve: list,
                    initial_cash: float, timeframe: str) -> dict:
    """Aggrega todas as metricas em um dicionario serializavel."""
    from investai_core.contracts import timeframe_ms

    step_ms = timeframe_ms(timeframe)
    bp_year = bars_per_year_ms(step_ms)
    final_equity = equity_curve[-1] if equity_curve else initial_cash
    returns = returns_from_equity(equity_curve)
    years = (
        len(returns) / bp_year if bp_year else 0.0
    )
    dd = max_drawdown(equity_curve)
    return {
        "initial_cash": initial_cash,
        "final_equity": final_equity,
        "total_return_percent": total_return(final_equity, initial_cash)
        * 100.0,
        "cagr": cagr(final_equity, initial_cash, years),
        "max_drawdown_percent": dd["percent"],
        "sharpe": sharpe_ratio(returns, bp_year),
        "sortino": sortino_ratio(returns, bp_year),
        "annualized_volatility": annualized_volatility(returns, bp_year),
        "profit_factor": profit_factor(trades),
        "win_rate": win_rate(trades),
        "expectancy": expectancy(trades),
        "trade_count": len(trades),
        "bars": len(equity_curve),
        "bars_per_year": bp_year,
        "years": years,
    }
