"""Adaptador REST da KuCoin (API publica, sem credenciais).

STATUS: FUNCIONAL (depende de rede externa — nao exercitavel em
sandbox offline; o caminho de falha de rede e testado por injecao).

Formato nativo KuCoin (lista posicional, do MAIS NOVO para o MAIS
ANTIGO):
    [openTime(seg), open, close, high, low, volume, turnover]
"""

from datetime import datetime, timedelta, timezone

from investai_core.errors import ProviderError, ValidationError
from investai_data.provider import MarketDataProvider
from investai_data.sources._http import get_json

KUCOIN_BASE = "https://api.kucoin.com"

_TIMEFRAME_TO_KUCOIN = {
    "1m": "1min",
    "5m": "5min",
    "15m": "15min",
    "1h": "1hour",
    "4h": "4hour",
    "1d": "1day",
    "1w": "1week",
}

_STEP_SECONDS = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
    "1w": 604800,
}


def to_kucoin_symbol(symbol: str) -> str:
    """BTCUSDT -> BTC-USDT (pares com quote USDT/USDC/USD)."""
    raw = symbol.strip().upper()
    if "-" in raw:
        return raw
    for quote in ("USDT", "USDC", "USD"):
        if raw.endswith(quote) and len(raw) > len(quote):
            return f"{raw[:-len(quote)]}-{quote}"
    raise ValidationError(
        f"Par nao suportado pela adaptacao KuCoin: {symbol!r} "
        "(use pares quote USDT/USDC/USD)"
    )


def to_kucoin_type(timeframe: str) -> str:
    try:
        return _TIMEFRAME_TO_KUCOIN[timeframe]
    except KeyError:
        raise ValidationError(
            f"Timeframe {timeframe!r} nao suportado na KuCoin"
        ) from None


def kline_to_canonical(raw: list) -> dict:
    """Converte uma linha KuCoin em canonico (epoch ms ascendente)."""
    if not isinstance(raw, (list, tuple)) or len(raw) < 6:
        raise ValidationError(f"Payload KuCoin invalido: {raw!r}")
    return {
        "open_time_ms": int(float(raw[0]) * 1000),
        "open": float(raw[1]),
        "close": float(raw[2]),
        "high": float(raw[3]),
        "low": float(raw[4]),
        "volume": float(raw[5]),
    }


class KuCoinRestSource(MarketDataProvider):
    """Provider REST publico da KuCoin (OHLCV klines)."""

    name = "kucoin"
    asset_class = "CRYPTO"
    simulated = False

    def __init__(self, base_url: str = KUCOIN_BASE, timeout: float = 10.0):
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
        kucoin_symbol = to_kucoin_symbol(symbol)
        kucoin_type = to_kucoin_type(timeframe)

        params = {
            "symbol": kucoin_symbol,
            "type": kucoin_type,
            "limit": min(max(int(limit), 1), 1500),
        }
        if end_time is not None:
            if end_time.tzinfo is None:
                end_time = end_time.replace(tzinfo=timezone.utc)
            end_epoch = int(end_time.timestamp())
            params["endAt"] = end_epoch
            params["startAt"] = end_epoch - (
                _STEP_SECONDS[timeframe] * params["limit"]
            )

        payload = get_json(
            f"{self.base_url}/api/v1/market/candles",
            params,
            timeout=self.timeout,
        )
        if not isinstance(payload, dict) or "data" not in payload:
            raise ProviderError(
                f"Payload KuCoin inesperado: {type(payload).__name__}"
            )
        data = payload.get("data") or []
        if not isinstance(data, list):
            raise ProviderError("Payload KuCoin.data nao e lista")

        rows = [kline_to_canonical(item) for item in data]
        rows.sort(key=lambda r: r["open_time_ms"])  # KuCoin: desc -> asc
        return rows
