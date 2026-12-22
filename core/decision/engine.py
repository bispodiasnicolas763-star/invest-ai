from math import isfinite


class DecisionEngine:

    def __init__(self, minimum_score=70):
        self.minimum_score = minimum_score

    def evaluate(self, asset, analysis):

        required = [
            "preco",
            "rsi",
            "volatilidade_percentual",
            "sinal",
            "regime"
        ]

        for key in required:
            if key not in analysis:
                raise ValueError(f"Dado ausente: {key}")

            value = analysis[key]

            if isinstance(value, (int, float)):
                if not isfinite(value):
                    raise ValueError(f"Dado invalido: {key}")

        price = float(analysis["preco"])
        rsi = float(analysis["rsi"])
        volatility = float(
            analysis["volatilidade_percentual"]
        )

        if price <= 0:
            raise ValueError("Preco invalido.")

        if not 0 <= rsi <= 100:
            raise ValueError("RSI invalido.")

        if volatility < 0:
            raise ValueError("Volatilidade invalida.")

        signal = analysis["sinal"]
        regime = analysis["regime"]

        score = 0
        reasons = []

        if signal == "POSSIVEL_ALTA":
            score += 35
            reasons.append("Tendencia potencial de alta")

        elif signal == "POSSIVEL_BAIXA":
            score += 35
            reasons.append("Tendencia potencial de baixa")

        else:
            reasons.append("Sem tendencia definida")

        if regime in ("ALTA", "BAIXA"):
            score += 20
            reasons.append("Regime direcional")

        if 35 <= rsi <= 65:
            score += 20
            reasons.append("RSI em faixa intermediaria")

        elif 25 <= rsi <= 75:
            score += 10

        if 0.1 <= volatility <= 3:
            score += 15
            reasons.append("Volatilidade moderada")

        elif volatility <= 5:
            score += 5

        direction = (
            "COMPRA"
            if signal == "POSSIVEL_ALTA"
            else "VENDA"
            if signal == "POSSIVEL_BAIXA"
            else "AGUARDAR"
        )

        if direction == "AGUARDAR":
            score = 0

        approved = (
            direction != "AGUARDAR"
            and score >= self.minimum_score
        )

        return {
            "ativo": asset,
            "direcao": direction,
            "pontuacao": score,
            "status": (
                "OPORTUNIDADE_PARA_SIMULACAO"
                if approved
                else "REJEITADA"
            ),
            "motivos": reasons,
            "execucao": "DESATIVADA"
        }

    def rank(self, opportunities):

        evaluated = [
            self.evaluate(asset, analysis)
            for asset, analysis in opportunities.items()
        ]

        evaluated.sort(
            key=lambda item: item["pontuacao"],
            reverse=True
        )

        return evaluated
