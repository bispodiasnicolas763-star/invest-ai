"""Adaptador REST da Binance Spot (API publica, sem credenciais).

STATUS: FUNCIONAL (depende de rede externa — nao exercitavel em
sandbox offline; o caminho de falha de rede e testado por injecao).
E o MESMO endpoint publico ja usado pelo repositorio legado
(data-api/api.klines em markets/data_feed.py).

Formato nativo Binance (lista posicional, ASCENDENTE):
    [openTime(ms), open, high, low, close, volume, closeTime(ms), ...]
"""

from datetime import datetime, timezone

from investai_core.errors import ProviderError, ValidationError
from investai_data.provider import MarketDataProvider
from investai_data.sources._http import get_json

BINANCE_BASE = "https://api.binance.com"

_TIMEFRAME_TO_BINANCE = {
    "1m": "1m",
    "5m": "5m",
    "15m": "15m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
    "1w": "1w",
}


def to_binance_interval(timeframe: str) -> str:
    try:
        return _TIMEFRAME_TO_BINANCE[timeframe]
    except KeyError:
        raise ValidationError(
            f"Timeframe {timeframe!r} nao suportado na Binance"
        ) from None


def kline_to_canonical(raw: list) -> dict:
    """Converte uma linha Binance em canonico."""
    if not isinstance(raw, (list, tuple)) or len(raw) < 6:
        raise ValidationError(f"Payload Binance invalido: {raw!r}")
    return {
        "open_time_ms": int(raw[0]),
        "open": float(raw[1]),
        "high": float(raw[2]),
        "low": float(raw[3]),
        "close": float(raw[4]),
        "volume": float(raw[5]),
    }


class BinanceRestSource(MarketDataProvider):
    """Provider REST publico da Binance (klines spot)."""

    name = "binance"
    asset_class = "CRYPTO"
    simulated = False

    def __init__(self, base_url: str = BINANCE_BASE, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def fetch_rows(
        self,
        symbol: str,
        timeframe: str,
        *,
        limit: int = 100,
        end_time: datetime | None = None,
    ) -> list:
        interval = to_binance_interval(timeframe)
        params = {
            "symbol": symbol.strip().upper(),
            "interval": interval,
            "limit": min(max(int(limit), 1), 1000),
        }
        if end_time is not None:
            if end_time.tzinfo is None:
                end_time = end_time.replace(tzinfo=timezone.utc)
            params["endTime"] = int(end_time.timestamp() * 1000)

        payload = get_json(
            f"{self.base_url}/api/v3/klines",
            params,
            timeout=self.timeout,
        )
        if not isinstance(payload, list):
            raise ProviderError(
                f"Payload Binance inesperado: {type(payload).__name__}"
            )
        return [kline_to_canonical(item) for item in payload]
