from core.intelligence.market import MarketIntelligence


class StrategyLab:

    def __init__(self):
        self.analyzer = MarketIntelligence()

    def evaluate(self, prices):
        result = self.analyzer.analyze(prices)

        short = result["media_curta"]
        long = result["media_longa"]
        price = result["preco"]

        spread = abs(short - long) / price * 100

        if spread <= 0.5:
            regime = "LATERAL"
            signal = "NEUTRO"

        elif short > long:
            regime = "ALTA"
            signal = result["sinal"]

        else:
            regime = "BAIXA"
            signal = result["sinal"]

        return {
            "regime": regime,
            "sinal": signal,
            "rsi": result["rsi"],
            "diferenca_medias_percentual": round(spread, 4),
            "decisao": (
                "OPORTUNIDADE_PARA_ESTUDO"
                if signal in ("POSSIVEL_ALTA", "POSSIVEL_BAIXA")
                else "AGUARDAR"
            )
        }
