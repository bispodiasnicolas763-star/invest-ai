"""Normalizacao de linhas canonicas em Bar (contrato do CORE)."""

from datetime import datetime, timezone
from math import isfinite
from numbers import Real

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
    if isinstance(epoch_ms, bool) or not isinstance(epoch_ms, Real):
        raise ContractError("Timestamp invalido ou fora da faixa numerica")
    try:
        number = float(epoch_ms)
    except (TypeError, ValueError, OverflowError):
        raise ContractError("Timestamp invalido ou fora da faixa numerica") from None
    if not isfinite(number) or not number.is_integer():
        raise ContractError("Timestamp invalido ou fora da faixa numerica")
    try:
        return datetime.fromtimestamp(int(number) / 1000.0, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        raise ContractError("Timestamp fora do intervalo de datetime") from None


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
        adjusted=row.get("adjusted", False),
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
