"""Metricas de performance de backtest (puras, sem estado).

Todas as entradas numericas sao validadas como finitas e sem booleanos.
`None` indica metrica nao calculavel (ex.: profit factor sem trades de
perda) — nunca inventamos valor para mascarar dados insuficientes.
"""

from math import isfinite, sqrt
from numbers import Real


def _finite_number(name: str, value) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} deve ser numerico")
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{name} deve ser finito") from None
    if not isfinite(number):
        raise ValueError(f"{name} deve ser finito")
    return number


def _finite_series(name: str, values) -> list[float]:
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} deve ser uma sequencia")
    try:
        items = list(values)
    except TypeError:
        raise ValueError(f"{name} deve ser uma sequencia") from None
    return [_finite_number(f"{name}[{i}]", value)
            for i, value in enumerate(items)]


def _annualization(bars_per_year) -> int:
    if isinstance(bars_per_year, bool) or not isinstance(bars_per_year, int):
        raise ValueError("bars_per_year deve ser inteiro")
    if bars_per_year <= 0:
        raise ValueError("bars_per_year deve ser > 0")
    return bars_per_year


def _trade_pnls(trades) -> list[float]:
    if isinstance(trades, (str, bytes)):
        raise ValueError("trades deve ser uma sequencia")
    try:
        items = list(trades)
    except TypeError:
        raise ValueError("trades deve ser uma sequencia") from None
    pnls = []
    for index, trade in enumerate(items):
        try:
            pnl = trade.net_pnl
        except AttributeError:
            raise ValueError(f"trades[{index}] sem net_pnl") from None
        pnls.append(_finite_number(f"trades[{index}].net_pnl", pnl))
    return pnls


def total_return(final_equity: float, initial_cash: float) -> float:
    final_equity = _finite_number("final_equity", final_equity)
    initial_cash = _finite_number("initial_cash", initial_cash)
    if initial_cash <= 0:
        raise ValueError("initial_cash deve ser > 0")
    result = (final_equity - initial_cash) / initial_cash
    if not isfinite(result):
        raise ValueError("retorno total excede faixa numerica")
    return result


def cagr(final_equity: float, initial_cash: float, years: float) -> float | None:
    final_equity = _finite_number("final_equity", final_equity)
    initial_cash = _finite_number("initial_cash", initial_cash)
    years = _finite_number("years", years)
    if years <= 0 or initial_cash <= 0 or final_equity <= 0:
        return None
    try:
        value = (final_equity / initial_cash) ** (1.0 / years) - 1.0
    except (OverflowError, ZeroDivisionError):
        return None
    return value if isfinite(value) else None


def max_drawdown(equity: list) -> dict:
    """Maior queda pico->fundo da curva de equity (em percentual)."""
    equity = _finite_series("equity", equity)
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
            if not isfinite(drawdown):
                raise ValueError("drawdown excede faixa numerica")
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
    equity = _finite_series("equity", equity)
    out = []
    for prev, curr in zip(equity, equity[1:]):
        if prev == 0:
            out.append(0.0)
        else:
            value = (curr - prev) / prev
            if not isfinite(value):
                raise ValueError("retorno por barra excede faixa numerica")
            out.append(value)
    return out


def _mean(values: list) -> float:
    try:
        value = sum(values) / len(values) if values else 0.0
    except OverflowError:
        raise ValueError("media excede faixa numerica") from None
    if not isfinite(value):
        raise ValueError("media nao-finita")
    return value


def _std(values: list) -> float:
    if len(values) < 2:
        return 0.0
    mean = _mean(values)
    try:
        var = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    except OverflowError:
        raise ValueError("variancia excede faixa numerica") from None
    if not isfinite(var):
        raise ValueError("variancia nao-finita")
    return sqrt(var)


def sharpe_ratio(returns: list, bars_per_year: int,
                 risk_free: float = 0.0) -> float | None:
    """Sharpe anualizado a partir de retornos por barra."""
    returns = _finite_series("returns", returns)
    bars_per_year = _annualization(bars_per_year)
    risk_free = _finite_number("risk_free", risk_free)
    if not returns:
        return None
    excess = [r - risk_free / bars_per_year for r in returns]
    deviation = _std(excess)
    if deviation <= 1e-12:
        return 0.0
    result = _mean(excess) / deviation * sqrt(bars_per_year)
    return result if isfinite(result) else None


def sortino_ratio(returns: list, bars_per_year: int,
                  risk_free: float = 0.0) -> float | None:
    """Sortino anualizado (penaliza apenas downside deviation)."""
    returns = _finite_series("returns", returns)
    bars_per_year = _annualization(bars_per_year)
    risk_free = _finite_number("risk_free", risk_free)
    if not returns:
        return None
    excess = [r - risk_free / bars_per_year for r in returns]
    downside = [min(r, 0.0) for r in excess]
    if not downside or all(r == 0 for r in downside):
        return None
    mean_excess = _mean(excess)
    try:
        down_dev = sqrt(sum(r ** 2 for r in downside) / len(downside))
    except OverflowError:
        raise ValueError("downside deviation excede faixa numerica") from None
    if not isfinite(down_dev) or down_dev == 0:
        return None
    result = mean_excess / down_dev * sqrt(bars_per_year)
    return result if isfinite(result) else None


def annualized_volatility(returns: list, bars_per_year: int) -> float | None:
    returns = _finite_series("returns", returns)
    bars_per_year = _annualization(bars_per_year)
    if not returns:
        return None
    result = _std(returns) * sqrt(bars_per_year)
    return result if isfinite(result) else None


def profit_factor(trades: list) -> float | None:
    """Gross profit / gross loss; None quando nao ha perdas."""
    pnls = _trade_pnls(trades)
    try:
        wins = sum(value for value in pnls if value > 0)
        losses = sum(value for value in pnls if value < 0)
    except OverflowError:
        raise ValueError("PnL agregado excede faixa numerica") from None
    if not isfinite(wins) or not isfinite(losses):
        raise ValueError("PnL agregado nao-finito")
    if losses == 0:
        return None
    value = wins / abs(losses)
    return value if isfinite(value) else None


def win_rate(trades: list) -> float | None:
    pnls = _trade_pnls(trades)
    if not pnls:
        return None
    return sum(1 for value in pnls if value > 0) / len(pnls)


def expectancy(trades: list) -> float | None:
    """PnL medio por trade."""
    pnls = _trade_pnls(trades)
    if not pnls:
        return None
    return _mean(pnls)


def bars_per_year_ms(step_ms: int) -> int:
    """Barras por ano para um timeframe em milissegundos."""
    if isinstance(step_ms, bool) or not isinstance(step_ms, int):
        raise ValueError("step_ms deve ser inteiro")
    if step_ms <= 0:
        raise ValueError("step_ms deve ser > 0")
    result = round(365 * 24 * 3600 * 1000 / step_ms)
    if result <= 0:
        raise ValueError("step_ms produz menos de uma barra por ano")
    return result


def compute_metrics(trades: list, equity_curve: list,
                    initial_cash: float, timeframe: str) -> dict:
    """Aggrega todas as metricas em um dicionario serializavel."""
    from investai_core.contracts import timeframe_ms

    initial_cash = _finite_number("initial_cash", initial_cash)
    if initial_cash <= 0:
        raise ValueError("initial_cash deve ser > 0")
    trades = list(trades)
    pnls = _trade_pnls(trades)
    equity_curve = _finite_series("equity_curve", equity_curve)
    step_ms = timeframe_ms(timeframe)
    bp_year = bars_per_year_ms(step_ms)
    final_equity = equity_curve[-1] if equity_curve else initial_cash
    returns = returns_from_equity(equity_curve)
    years = len(returns) / bp_year if bp_year else 0.0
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
