"""Biblioteca de estrategias (somente sugestoes de logica de trading).

Contrato:
- `evaluate(bars, index=None)` -> Signal(action="LONG"|"FLAT", ...)
- Sem estado entre chamadas exceto quando documentado; sem I/O; sem
  acesso a risk/execution — o QUANT NAO autoriza nada.
- Durante a aquecimento retorna FLAT com reason["status"]="WARMUP".
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from investai_quant.indicators import atr as atr_fn
from investai_quant.indicators import ema, rolling_mean, rsi as rsi_fn


@dataclass(frozen=True)
class Signal:
    """Sugestao de posicao para UMA barra (nao e ordem)."""

    action: str  # "LONG" ou "FLAT"
    strength: float  # 0..100
    reason: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.action not in ("LONG", "FLAT"):
            raise ValueError(f"acao invalida: {self.action!r}")


class Strategy(ABC):
    """Base de estrategias do QUANT."""

    name: str = "strategy"
    min_bars: int = 1

    @abstractmethod
    def evaluate(self, bars: list, index: int | None = None) -> Signal:
        """Avalia a barra `index` (padrao: ultima) da serie `bars`."""

    @staticmethod
    def _resolve_index(bars: list, index: int | None) -> int:
        if not bars:
            raise ValueError("Serie de barras vazia.")
        if index is None:
            return len(bars) - 1
        if not 0 <= index < len(bars):
            raise IndexError(f"index {index} fora da serie")
        return index

    @staticmethod
    def _warmup(reason: dict | None = None) -> Signal:
        data = {"status": "WARMUP"}
        if reason:
            data.update(reason)
        return Signal("FLAT", 0.0, data)


class MovingAverageCross(Strategy):
    """Cruzcamento de medias moveis (EMA rapida x lenta)."""

    name = "ma_cross"

    def __init__(self, fast: int = 5, slow: int = 20):
        if fast >= slow:
            raise ValueError("fast deve ser menor que slow")
        self.fast = fast
        self.slow = slow
        self.min_bars = slow

    def evaluate(self, bars: list, index: int | None = None) -> Signal:
        i = self._resolve_index(bars, index)
        if i < self.slow - 1:
            return self._warmup()
        closes = [b.close for b in bars[: i + 1]]
        fast_ma = ema(closes, self.fast)[-1]
        slow_ma = ema(closes, self.slow)[-1]
        diff_pct = (fast_ma - slow_ma) / slow_ma * 100.0
        if fast_ma > slow_ma:
            strength = min(abs(diff_pct) * 10.0, 100.0)
            return Signal(
                "LONG",
                strength,
                {
                    "status": "OK",
                    "fast_ema": fast_ma,
                    "slow_ema": slow_ma,
                    "diff_pct": diff_pct,
                },
            )
        return Signal(
            "FLAT",
            min(abs(diff_pct) * 10.0, 100.0),
            {
                "status": "OK",
                "fast_ema": fast_ma,
                "slow_ema": slow_ma,
                "diff_pct": diff_pct,
            },
        )


class RsiReversion(Strategy):
    """Reversao a media por RSI: compra sobrevendido, sai ao normalizar."""

    name = "rsi_reversion"

    def __init__(self, period: int = 14, buy_below: float = 30.0,
                 exit_above: float = 70.0):
        if not 0 < buy_below < exit_above < 100:
            raise ValueError("limites RSI invalidos")
        self.period = period
        self.buy_below = buy_below
        self.exit_above = exit_above
        self.min_bars = period + 1

    def evaluate(self, bars: list, index: int | None = None) -> Signal:
        i = self._resolve_index(bars, index)
        if i < self.period:
            return self._warmup()
        closes = [b.close for b in bars[: i + 1]]
        value = rsi_fn(closes, self.period)[-1]
        if value < self.buy_below:
            return Signal(
                "LONG",
                min((self.buy_below - value) / self.buy_below * 100.0,
                    100.0),
                {"status": "OK", "rsi": value},
            )
        return Signal(
            "FLAT",
            min(max(value - self.buy_below, 0.0), 100.0),
            {"status": "OK", "rsi": value},
        )


class VolatilityBreakout(Strategy):
    """Breakout de range: fecha acima do maximo das N barras anteriores."""

    name = "vol_breakout"

    def __init__(self, lookback: int = 20, atr_period: int = 14,
                 atr_multiple: float = 1.0):
        if lookback < 2 or atr_period < 2:
            raise ValueError("lookback/atr_period muito pequenos")
        self.lookback = lookback
        self.atr_period = atr_period
        self.atr_multiple = atr_multiple
        self.min_bars = max(lookback, atr_period + 1)

    def evaluate(self, bars: list, index: int | None = None) -> Signal:
        i = self._resolve_index(bars, index)
        if i < self.min_bars - 1:
            return self._warmup()
        # range das barras ANTERIORES (sem olhar a atual — sem look-ahead)
        prior = bars[i - self.lookback: i]
        prior_high = max(b.high for b in prior)
        current = bars[i]
        threshold = prior_high + self.atr_multiple * (
            atr_fn(
                [b.high for b in bars[: i + 1]],
                [b.low for b in bars[: i + 1]],
                [b.close for b in bars[: i + 1]],
                self.atr_period,
            )[-1]
            or 0.0
        )
        if current.close > threshold:
            excess = (current.close - threshold) / threshold * 100.0
            return Signal(
                "LONG",
                min(excess * 50.0 + 10.0, 100.0),
                {
                    "status": "OK",
                    "prior_high": prior_high,
                    "threshold": threshold,
                },
            )
        return Signal(
            "FLAT",
            0.0,
            {"status": "OK", "prior_high": prior_high,
             "threshold": threshold},
        )
