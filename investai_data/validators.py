"""Validacao de qualidade de dados de mercado.

Duas camadas:
1. `check_canonical`  — por linha, ANTES de virar Bar (motivo unico).
2. `detect_gaps`/`summarize` — por serie de barras (completude/frescor).

Regra de ouro: dado invalido e REJEITADO com motivo; nunca e inventado,
interpolado ou silenciosamente corrigido.
"""

from collections import Counter
from datetime import datetime, timezone
from math import isfinite

from investai_core.contracts import timeframe_ms
from investai_data.normalize import CANONICAL_FIELDS

# Campos obrigatorios e tipos
_REQUIRED = frozenset(CANONICAL_FIELDS)


def check_canonical(row) -> str | None:
    """Retorna o motivo da rejeicao ou None se a linha for valida."""
    if not isinstance(row, dict):
        return "NOT_A_DICT"

    missing = _REQUIRED - row.keys()
    if missing:
        return "MISSING_FIELD"
    if "adjusted" in row and not isinstance(row["adjusted"], bool):
        return "INVALID_ADJUSTED"

    # timestamp
    ts = row["open_time_ms"]
    if isinstance(ts, bool) or not isinstance(ts, (int, float)):
        return "INVALID_TIMESTAMP"
    try:
        timestamp_number = float(ts)
    except (OverflowError, TypeError, ValueError):
        return "INVALID_TIMESTAMP"
    if (not isfinite(timestamp_number) or timestamp_number <= 0
            or not timestamp_number.is_integer()):
        return "INVALID_TIMESTAMP"

    for field in ("open", "high", "low", "close", "volume"):
        value = row[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return "NON_NUMERIC"
        try:
            finite = isfinite(float(value))
        except (OverflowError, TypeError, ValueError):
            finite = False
        if not finite:
            return "NON_FINITE"

    open_ = float(row["open"])
    high = float(row["high"])
    low = float(row["low"])
    close = float(row["close"])
    volume = float(row["volume"])

    if open_ <= 0 or high <= 0 or low <= 0 or close <= 0:
        return "NON_POSITIVE_PRICE"
    if volume < 0:
        return "NEGATIVE_VOLUME"
    if high < low:
        return "HIGH_LT_LOW"
    if not (low <= open_ <= high):
        return "OPEN_OUT_OF_RANGE"
    if not (low <= close <= high):
        return "CLOSE_OUT_OF_RANGE"
    return None


def sort_and_dedupe(bars: list) -> list:
    """Ordena por tempo e remove duplicatas exatas (mantem a ULTIMA)."""
    ordered = sorted(bars, key=lambda b: b.open_time)
    deduped: dict = {}
    for bar in ordered:
        deduped[bar.open_time] = bar  # sobrescreve => mantem a ultima
    return list(deduped.values())


def detect_gaps(bars: list, timeframe: str, max_report: int = 100) -> dict:
    """Detecta buracos na serie (candles ausentes).

    Retorna {"expected": n, "missing": k, "gaps": [(epoch_ms, qty)]}.
    """
    step_ms = timeframe_ms(timeframe)
    gaps = []
    missing_total = 0
    for prev, curr in zip(bars, bars[1:]):
        diff = int(
            (curr.open_time - prev.open_time).total_seconds() * 1000
        )
        if diff <= step_ms:
            continue  # igual ou menor: igualdade cobre dedupe p/ serie
        slots = diff // step_ms - 1
        if slots <= 0:
            continue
        missing_total += slots
        if len(gaps) < max_report:
            gaps.append((int(prev.open_time.timestamp() * 1000), slots))
    return {
        "expected": len(bars) + missing_total,
        "missing": missing_total,
        "gaps": gaps,
    }


def summarize(bars: list, timeframe: str, now: datetime | None = None) -> dict:
    """Resumo de qualidade da serie (frescor, completude, estatisticas)."""
    if not bars:
        return {
            "count": 0,
            "first_ms": None,
            "last_ms": None,
            "missing": 0,
            "stale": True,
            "mean_volume": 0.0,
        }

    now = now or datetime.now(timezone.utc)
    step_ms = timeframe_ms(timeframe)
    last = bars[-1].open_time
    age_ms = (now - last).total_seconds() * 1000
    gaps = detect_gaps(bars, timeframe)
    return {
        "count": len(bars),
        "first_ms": int(bars[0].open_time.timestamp() * 1000),
        "last_ms": int(last.timestamp() * 1000),
        "missing": gaps["missing"],
        # serie e considerada desatualizada se faltam 2+ slots
        "stale": age_ms >= 2 * step_ms,
        "mean_volume": sum(b.volume for b in bars) / len(bars),
    }
