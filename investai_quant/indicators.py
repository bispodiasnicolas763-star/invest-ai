"""Indicadores tecnicos puros (sem estado, sem I/O).

Convencoes:
- Retornam listas do MESMO tamanho da entrada.
- Durante a aquecimento (warmup) a posicao e `None`.
- RSI e ATR usam suavizacao de Wilder (mesma familia do repositorio
  legado em core/intelligence/atr.py — matematica identica, codigo
  proprio e testado aqui).
"""

from math import isfinite, sqrt
from numbers import Real


def rolling_mean(values, period: int) -> list:
    """Media simples movivel; `None` ate completar `period` valores."""
    values = _numeric_series("values", values)
    _check_period(period, len(values))
    out = [None] * len(values)
    total = 0.0
    for i, value in enumerate(values):
        total += value
        if i >= period:
            total -= values[i - period]
        if not isfinite(total):
            raise ValueError("soma movel excede faixa numerica")
        if i >= period - 1:
            result = total / period
            if not isfinite(result):
                raise ValueError("media movel nao-finita")
            out[i] = result
    return out


def rolling_std(values, period: int) -> list:
    """Desvio padrao movivel (populacional, ddof=0); `None` no warmup."""
    values = _numeric_series("values", values)
    _check_period(period, len(values))
    out = [None] * len(values)
    for i in range(period - 1, len(values)):
        window = values[i - period + 1: i + 1]
        try:
            mean = sum(window) / period
            var = sum((v - mean) ** 2 for v in window) / period
        except OverflowError:
            raise ValueError("variancia movel excede faixa numerica") from None
        if not isfinite(mean) or not isfinite(var):
            raise ValueError("desvio movel nao-finito")
        out[i] = sqrt(var)
    return out


def ema(values, period: int) -> list:
    """Exponential moving average semeada pela SMA dos primeiros `period`."""
    values = _numeric_series("values", values)
    _check_period(period, len(values))
    out = [None] * len(values)
    alpha = 2.0 / (period + 1)
    try:
        seed = sum(values[:period]) / period
    except OverflowError:
        raise ValueError("semente EMA excede faixa numerica") from None
    if not isfinite(seed):
        raise ValueError("semente EMA nao-finita")
    out[period - 1] = seed
    for i in range(period, len(values)):
        out[i] = alpha * values[i] + (1 - alpha) * out[i - 1]
        if not isfinite(out[i]):
            raise ValueError("EMA excede faixa numerica")
    return out


def rsi(closes, period: int = 14) -> list:
    """RSI de Wilder (0..100). Warmup: primeiros `period` fechamentos."""
    closes = _numeric_series("closes", closes)
    _check_period(period, len(closes), minimum=2)
    n = len(closes)
    out = [None] * n
    if n <= period:
        return out

    gains = losses = 0.0
    for i in range(1, period + 1):
        delta = closes[i] - closes[i - 1]
        if not isfinite(delta):
            raise ValueError("variacao de preco excede faixa numerica")
        if delta >= 0:
            gains += delta
        else:
            losses -= delta
    avg_gain = gains / period
    avg_loss = losses / period
    if not isfinite(avg_gain) or not isfinite(avg_loss):
        raise ValueError("RSI excede faixa numerica")
    out[period] = _rsi_value(avg_gain, avg_loss)

    for i in range(period + 1, n):
        delta = closes[i] - closes[i - 1]
        if not isfinite(delta):
            raise ValueError("variacao de preco excede faixa numerica")
        gain = delta if delta > 0 else 0.0
        loss = -delta if delta < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        if not isfinite(avg_gain) or not isfinite(avg_loss):
            raise ValueError("RSI excede faixa numerica")
        out[i] = _rsi_value(avg_gain, avg_loss)
    return out


def atr(highs, lows, closes, period: int = 14) -> list:
    """ATR de Wilder. Warmup: primeiros `period` barras de TR."""
    closes = _numeric_series("closes", closes)
    _check_period(period, len(closes))
    highs = _numeric_series("highs", highs)
    lows = _numeric_series("lows", lows)
    n = len(closes)
    if not (len(highs) == len(lows) == n):
        raise ValueError("highs/lows/closes devem ter o mesmo tamanho")
    for i, (high, low, close) in enumerate(zip(highs, lows, closes)):
        if high <= 0 or high < low or close <= 0 or low <= 0:
            raise ValueError(f"OHLC invalido no indice {i}")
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
        if not isfinite(tr):
            raise ValueError("true range excede faixa numerica")
        true_ranges.append(tr)

    # Semente em out[period]: media dos TRs das barras 0..period-1
    # (TR da barra 0 = range proprio, sem preco anterior).
    first_tr = highs[0] - lows[0]
    seed_values = [first_tr] + true_ranges[: period - 1]
    current = sum(seed_values) / period
    if not isfinite(current):
        raise ValueError("ATR excede faixa numerica")
    out[period] = current

    # Recursao de Wilder a partir da barra seguinte, incorporando o TR
    # da barra anterior (true_ranges[k] = TR da barra k+1).
    for i in range(period + 1, n):
        tr = true_ranges[i - 2]
        current = (current * (period - 1) + tr) / period
        if not isfinite(current):
            raise ValueError("ATR excede faixa numerica")
        out[i] = current
    return out


def bollinger(closes, period: int = 20, k: float = 2.0) -> list:
    """Bandas de Bollinger; retorna [(upper, middle, lower)] ou None."""
    if isinstance(k, bool) or not isinstance(k, Real):
        raise ValueError("k deve ser numerico")
    try:
        k = float(k)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("k deve ser finito") from None
    if not isfinite(k) or k < 0:
        raise ValueError("k deve ser finito e >= 0")
    closes = _numeric_series("closes", closes)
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
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    value = 100.0 - (100.0 / (1.0 + rs))
    if not isfinite(value):
        raise ValueError("RSI nao-finito")
    return value


def _check_period(period: int, size: int, minimum: int = 1) -> None:
    if isinstance(period, bool) or not isinstance(period, int):
        raise ValueError("period deve ser inteiro")
    if period < minimum:
        raise ValueError(f"period deve ser >= {minimum}")
    if size < 0:
        raise ValueError("serie nao pode ser negativa")


def _numeric_series(name: str, values) -> list:
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} deve ser uma sequencia numerica")
    try:
        sequence = list(values)
    except TypeError:
        raise ValueError(f"{name} deve ser uma sequencia numerica") from None
    result = []
    for index, value in enumerate(sequence):
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError(f"{name}[{index}] deve ser numerico")
        try:
            number = float(value)
        except (OverflowError, TypeError, ValueError):
            raise ValueError(f"{name}[{index}] deve ser finito") from None
        if not isfinite(number):
            raise ValueError(f"{name}[{index}] deve ser finito")
        result.append(number)
    return result
