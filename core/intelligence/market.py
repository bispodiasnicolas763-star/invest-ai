from statistics import mean
from math import sqrt, isfinite


class MarketIntelligence:

    def analyze(self, prices):
        if len(prices) < 20:
            raise ValueError("Necessario fornecer pelo menos 20 precos.")

        for price in prices:
            if isinstance(price, bool) or not isinstance(price, (int, float)):
                raise ValueError("Todos os precos devem ser numericos.")

            if not isfinite(price):
                raise ValueError("Os precos devem ser valores finitos.")

            if price <= 0:
                raise ValueError("Os precos devem ser positivos.")

        short_ma = mean(prices[-5:])
        long_ma = mean(prices[-20:])

        changes = [
            prices[i] - prices[i - 1]
            for i in range(1, len(prices))
        ]

        gains = [x for x in changes[-14:] if x > 0]
        losses = [-x for x in changes[-14:] if x < 0]

        avg_gain = sum(gains) / 14
        avg_loss = sum(losses) / 14

        if avg_loss == 0:
            rsi = 100 if avg_gain > 0 else 50
        else:
            rs = avg_gain / avg_loss
            rsi = 100 - (100 / (1 + rs))

        returns = [
            (prices[i] / prices[i - 1]) - 1
            for i in range(1, len(prices))
        ]

        volatility = sqrt(
            mean([(r - mean(returns)) ** 2 for r in returns])
        ) * 100

        if short_ma > long_ma and rsi < 70:
            signal = "POSSIVEL_ALTA"
        elif short_ma < long_ma and rsi > 30:
            signal = "POSSIVEL_BAIXA"
        else:
            signal = "NEUTRO"

        return {
            "preco": round(prices[-1], 6),
            "media_curta": round(short_ma, 6),
            "media_longa": round(long_ma, 6),
            "rsi": round(rsi, 2),
            "volatilidade_percentual": round(volatility, 4),
            "sinal": signal,
            "execucao": "DESATIVADA"
        }
