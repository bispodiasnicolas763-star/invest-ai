from collections.abc import Mapping
from math import isfinite


class AverageTrueRange:

    @staticmethod
    def _number(value, name):
        if isinstance(value, bool):
            raise ValueError(f"{name} deve ser numerico.")

        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"{name} deve ser numerico.")

        if not isfinite(number):
            raise ValueError(f"{name} deve ser finito.")

        return number

    @classmethod
    def calculate(cls, candles, period=14):
        if isinstance(period, bool) or not isinstance(period, int):
            raise ValueError("Periodo deve ser inteiro.")

        if period < 1:
            raise ValueError("Periodo deve ser positivo.")

        if not isinstance(candles, (list, tuple)):
            raise ValueError("Candles devem ser uma lista ou tupla.")

        if len(candles) < period + 1:
            raise ValueError(
                f"ATR({period}) exige pelo menos {period + 1} candles."
            )

        true_ranges = []
        previous_close = None

        for index, candle in enumerate(candles):
            if not isinstance(candle, Mapping):
                raise ValueError(f"Candle {index} invalido.")

            for field in ("high", "low", "close"):
                if field not in candle:
                    raise ValueError(
                        f"Candle {index}: campo ausente: {field}."
                    )

            high = cls._number(candle["high"], "High")
            low = cls._number(candle["low"], "Low")
            close = cls._number(candle["close"], "Close")

            if high <= 0 or low <= 0 or close <= 0:
                raise ValueError("Precos OHLC devem ser positivos.")

            if high < low:
                raise ValueError("High nao pode ser menor que Low.")

            if not low <= close <= high:
                raise ValueError("Close deve estar entre Low e High.")

            if previous_close is not None:
                true_range = max(
                    high - low,
                    abs(high - previous_close),
                    abs(low - previous_close),
                )
                true_ranges.append(true_range)

            previous_close = close

        atr = sum(true_ranges[:period]) / period

        for true_range in true_ranges[period:]:
            atr = ((atr * (period - 1)) + true_range) / period

        if not isfinite(atr) or atr <= 0:
            raise ValueError("ATR calculado invalido.")

        return atr

    @classmethod
    def stop_price(cls, entry, side, atr, multiplier=2.0):
        entry = cls._number(entry, "Entrada")
        atr = cls._number(atr, "ATR")
        multiplier = cls._number(multiplier, "Multiplicador")
        side = str(side).strip().upper()

        if entry <= 0 or atr <= 0 or multiplier <= 0:
            raise ValueError("Entrada, ATR e multiplicador devem ser positivos.")

        distance = atr * multiplier

        if side == "LONG":
            stop = entry - distance
        elif side == "SHORT":
            stop = entry + distance
        else:
            raise ValueError("Lado deve ser LONG ou SHORT.")

        if stop <= 0:
            raise ValueError("Stop calculado deve ser positivo.")

        return stop
