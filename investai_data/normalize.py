"""Normalizacao de linhas canonicas em Bar (contrato do CORE)."""

from datetime import datetime, timezone
from math import isfinite

from investai_core.contracts import Bar
from investai_core.errors import ContractError

CANONICAL_FIELDS = (
    "open_time_ms",
    "open",
    "high",
    "low",
    "close",
    "volume",
)


def epoch_ms_to_datetime(epoch_ms) -> datetime:
    """Converte epoch millis para datetime UTC consciente."""
    try:
        value = int(epoch_ms)
    except (TypeError, ValueError):
        raise ContractError(
            f"Timestamp invalido: {epoch_ms!r}"
        ) from None
    return datetime.fromtimestamp(value / 1000.0, tz=timezone.utc)


def canonical_to_bar(
    row: dict,
    symbol: str,
    timeframe: str,
    *,
    asset_class: str = "CRYPTO",
) -> Bar:
    """Converte uma linha canonica validada em Bar.

    Espera que `check_canonical(row)` ja tenha retornado None; ainda
    assim o construtor Bar valida novamente (defesa em profundidade).
    """
    if not isinstance(row, dict):
        raise ContractError(
            f"Linha canonica deve ser dict, veio {type(row).__name__}"
        )
    missing = [f for f in CANONICAL_FIELDS if f not in row]
    if missing:
        raise ContractError(f"Campos ausentes: {missing}")

    return Bar(
        symbol=symbol,
        timeframe=timeframe,
        open_time=epoch_ms_to_datetime(row["open_time_ms"]),
        open=float(row["open"]),
        high=float(row["high"]),
        low=float(row["low"]),
        close=float(row["close"]),
        volume=float(row["volume"]),
        asset_class=asset_class,
    )


def bar_to_canonical(bar: Bar) -> dict:
    """Converte Bar de volta ao formato canonico (util p/ testes/cache)."""
    return {
        "open_time_ms": int(
            bar.open_time.timestamp() * 1000
        ),
        "open": bar.open,
        "high": bar.high,
        "low": bar.low,
        "close": bar.close,
        "volume": bar.volume,
    }


def is_finite_number(value) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and isfinite(float(value))
    )
