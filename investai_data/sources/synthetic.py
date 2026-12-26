"""Fonte SINTETICA deterministica (SIMULADO — nunca e dado real).

Gera um passeio aleatorio geometrico reprodutivel por semente. Serve
para testes, demos e desenvolvimento offline. `simulated = True` e o
resultado carrega meta {"simulated": True} para que nenhum consumidor
confunda com dado real.
"""

import math
import random
from datetime import datetime, timedelta, timezone

from investai_core.contracts import timeframe_ms
from investai_data.provider import MarketDataProvider

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class SyntheticSource(MarketDataProvider):
    """Gerador deterministico de barras OHLCV (SIMULADO)."""

    name = "synthetic"
    asset_class = "CRYPTO"
    simulated = True

    def __init__(self, seed: int = 42, base_price: float = 100.0,
                 volatility: float = 0.01):
        self.seed = int(seed)
        self.base_price = float(base_price)
        self.volatility = float(volatility)

    def _rng(self, symbol: str, start_ms: int) -> random.Random:
        # Semente derivada por (seed, symbol, inicio) => fluxos distintos
        # e reprodutiveis por simbolo.
        return random.Random(f"{self.seed}:{symbol.upper()}:{start_ms}")

    def fetch_rows(
        self,
        symbol: str,
        timeframe: str,
        *,
        limit: int = 100,
        end_time: datetime | None = None,
    ) -> list:
        limit = max(int(limit), 1)
        step_ms = timeframe_ms(timeframe)

        if end_time is None:
            end_time = datetime.now(timezone.utc)
        elif end_time.tzinfo is None:
            end_time = end_time.replace(tzinfo=timezone.utc)
        # alinha o fim ao grid do timeframe (fecha a barra em curso)
        end_ms = int(end_time.timestamp() * 1000)
        end_ms -= end_ms % step_ms

        start_ms = end_ms - step_ms * limit
        rng = self._rng(symbol, start_ms)

        rows = []
        price = self.base_price * math.exp(rng.gauss(0.0, 0.05))
        for index in range(limit):
            open_ms = start_ms + index * step_ms
            open_price = price
            drift = rng.gauss(0.0, self.volatility)
            close_price = max(open_price * math.exp(drift), 0.01)
            span = abs(rng.gauss(0.0, self.volatility)) * open_price
            high = max(open_price, close_price) + span
            low = max(min(open_price, close_price) - span, 0.01)
            volume = abs(rng.gauss(500.0, 150.0)) + 1.0
            rows.append({
                "open_time_ms": open_ms,
                "open": round(open_price, 8),
                "high": round(high, 8),
                "low": round(low, 8),
                "close": round(close_price, 8),
                "volume": round(volume, 8),
            })
            price = close_price
        return rows
