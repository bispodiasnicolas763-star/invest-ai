"""Indicadores tecnicos puros (sem estado, sem I/O).

Convencoes:
- Retornam listas do MESMO tamanho da entrada.
- Durante a aquecimento (warmup) a posicao e `None`.
- RSI e ATR usam suavizacao de Wilder (mesma familia do repositorio
  legado em core/intelligence/atr.py — matematica identica, codigo
  proprio e testado aqui).
"""

from math import sqrt


def rolling_mean(values, period: int) -> list:
    """Media simples movivel; `None` ate completar `period` valores."""
    _check_period(period, len(values))
    out = [None] * len(values)
    total = 0.0
    for i, value in enumerate(values):
        total += value
        if i >= period:
            total -= values[i - period]
        if i >= period - 1:
            out[i] = total / period
    return out


def rolling_std(values, period: int) -> list:
    """Desvio padrao movivel (populacional, ddof=0); `None` no warmup."""
    _check_period(period, len(values))
    out = [None] * len(values)
    for i in range(period - 1, len(values)):
        window = values[i - period + 1: i + 1]
        mean = sum(window) / period
        var = sum((v - mean) ** 2 for v in window) / period
        out[i] = sqrt(var)
    return out


def ema(values, period: int) -> list:
    """Exponential moving average semeada pela SMA dos primeiros `period`."""
    _check_period(period, len(values))
    out = [None] * len(values)
    alpha = 2.0 / (period + 1)
    seed = sum(values[:period]) / period
    out[period - 1] = seed
    for i in range(period, len(values)):
        out[i] = alpha * values[i] + (1 - alpha) * out[i - 1]
    return out


def rsi(closes, period: int = 14) -> list:
    """RSI de Wilder (0..100). Warmup: primeiros `period` fechamentos."""
    if period < 2:
        raise ValueError("period do RSI deve ser >= 2")
    n = len(closes)
    out = [None] * n
    if n <= period:
        return out

    gains = losses = 0.0
    for i in range(1, period + 1):
        delta = closes[i] - closes[i - 1]
        if delta >= 0:
            gains += delta
        else:
            losses -= delta
    avg_gain = gains / period
    avg_loss = losses / period
    out[period] = _rsi_value(avg_gain, avg_loss)

    for i in range(period + 1, n):
        delta = closes[i] - closes[i - 1]
        gain = delta if delta > 0 else 0.0
        loss = -delta if delta < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        out[i] = _rsi_value(avg_gain, avg_loss)
    return out


def atr(highs, lows, closes, period: int = 14) -> list:
    """ATR de Wilder. Warmup: primeiros `period` barras de TR."""
    if period < 1:
        raise ValueError("period do ATR deve ser >= 1")
    n = len(closes)
    if not (len(highs) == len(lows) == n):
        raise ValueError("highs/lows/closes devem ter o mesmo tamanho")
    out = [None] * n
    if n <= period:
        return out

    true_ranges = []
    for i in range(1, n):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
        true_ranges.append(tr)

    # Semente em out[period]: media dos TRs das barras 0..period-1
    # (TR da barra 0 = range proprio, sem preco anterior).
    first_tr = highs[0] - lows[0]
    seed_values = [first_tr] + true_ranges[: period - 1]
    current = sum(seed_values) / period
    out[period] = current

    # Recursao de Wilder a partir da barra seguinte, incorporando o TR
    # da barra anterior (true_ranges[k] = TR da barra k+1).
    for i in range(period + 1, n):
        tr = true_ranges[i - 2]
        current = (current * (period - 1) + tr) / period
        out[i] = current
    return out


def bollinger(closes, period: int = 20, k: float = 2.0) -> list:
    """Bandas de Bollinger; retorna [(upper, middle, lower)] ou None."""
    middle = rolling_mean(closes, period)
    std = rolling_std(closes, period)
    out = [None] * len(closes)
    for i in range(len(closes)):
        if middle[i] is None:
            continue
        out[i] = (
            middle[i] + k * std[i],
            middle[i],
            middle[i] - k * std[i],
        )
    return out


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def _check_period(period: int, size: int) -> None:
    if period < 1:
        raise ValueError("period deve ser >= 1")
    if size < 0:
        raise ValueError("serie nao pode ser negativa")
