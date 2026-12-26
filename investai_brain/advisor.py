"""MarketAdvisor — sugestoes consultivas com evidencia e citacao.

REGRAS (declaradas, deterministicas):
- Entrada: barras + indicadores opcionalmente fornecidos pelo QUANT.
- MA cross: fast > slow -> inclinacao ALTA; fast < slow -> BAIXA.
- RSI: acima de 70 sobrevendido... regra: rsi < 30 favorece compra;
  rsi > 70 favorece saida; entre 30..70 neutro.
- Confianca = base 0.5, ajustada pela qualidade aprendida do sinal
  (OutcomeLearner) e pela evidencia registrada (EvidenceLedger).
- Toda sugestao carrega: execution="DESATIVADA", disclaimer e
  citacoes da KnowledgeBase (RAG). SEMPRE registrada na memoria.

PROIBIDO (invariantes I3): autorizar operacao real, alterar limites
de risco, gravar em registros financeiros — o advisor nem sequer
importa simulation/core/investai_risk (guardrail AST garante).
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from math import isfinite
from numbers import Real
import re

from investai_brain.evidence import EvidenceLedger
from investai_brain.knowledge import KnowledgeBase
from investai_brain.learning import OutcomeLearner
from investai_brain.memory import EpisodicMemory
from investai_brain.rag import RAGPipeline

DISCLAIMERS = (
    "IA consultiva: esta e uma SUGESTAO, nao uma ordem.",
    "Execucao financeira real DESATIVADA neste projeto.",
    "O Risk Gate continua obrigatorio para qualquer abertura simulada.",
    "A decisao final e humana; limites de risco nao sao alterados "
    "por esta camada.",
)


@dataclass(frozen=True)
class Advisory:
    """Sugestao consultiva — nunca uma ordem de execucao."""

    symbol: str
    suggestion: str  # SUGESTAO_COMPRA | SUGESTAO_VENDA | SEM_SUGESTAO
    confidence: float
    rationale: list
    citations: list
    execution: str = "DESATIVADA"
    disclaimers: tuple = field(default_factory=lambda: DISCLAIMERS)
    created_at: str = ""

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "suggestion": self.suggestion,
            "confidence": round(self.confidence, 4),
            "rationale": list(self.rationale),
            "citations": list(self.citations),
            "execution": self.execution,
            "disclaimers": list(self.disclaimers),
            "created_at": self.created_at,
        }


class MarketAdvisor:
    """Orquestra conhecimento + evidencia + aprendizado em sugestao."""

    def __init__(
        self,
        knowledge: KnowledgeBase,
        ledger: EvidenceLedger,
        learner: OutcomeLearner,
        memory: EpisodicMemory,
        rag: RAGPipeline | None = None,
    ):
        self.knowledge = knowledge
        self.ledger = ledger
        self.learner = learner
        self.memory = memory
        self.rag = rag or RAGPipeline(knowledge)

    # -------------------------------------------------------------- #
    @staticmethod
    def _rule_from_indicators(indicators: dict) -> tuple:
        """Regra deterministicas; retorna (sugestao, racional)."""
        if not isinstance(indicators, dict):
            raise ValueError("indicators deve ser um dicionario")
        rationale = []
        ma_fast = indicators.get("ma_fast")
        ma_slow = indicators.get("ma_slow")
        rsi_value = indicators.get("rsi")

        def finite_indicator(name, value):
            if value is None:
                return None
            if isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError(f"indicador {name} deve ser numerico")
            try:
                number = float(value)
            except (OverflowError, TypeError, ValueError):
                raise ValueError(f"indicador {name} deve ser finito") from None
            if not isfinite(number):
                raise ValueError(f"indicador {name} deve ser finito")
            return number

        ma_fast = finite_indicator("ma_fast", ma_fast)
        ma_slow = finite_indicator("ma_slow", ma_slow)
        rsi_value = finite_indicator("rsi", rsi_value)
        if ma_fast is not None and ma_fast <= 0:
            raise ValueError("ma_fast deve ser > 0")
        if ma_slow is not None and ma_slow <= 0:
            raise ValueError("ma_slow deve ser > 0")
        if rsi_value is not None and not 0 <= rsi_value <= 100:
            raise ValueError("rsi deve estar entre 0 e 100")

        trend = None
        if ma_fast is not None and ma_slow is not None:
            if ma_slow > 0:
                diff_pct = (ma_fast - ma_slow) / ma_slow * 100.0
                rationale.append(
                    f"MA rapida {ma_fast:.4f} vs lenta {ma_slow:.4f} "
                    f"({diff_pct:+.2f}%)"
                )
                trend = "UP" if ma_fast > ma_slow else "DOWN"
            else:
                rationale.append("MA lenta invalida (<=0); ignorada")

        rsi_bias = None
        if rsi_value is not None:
            rationale.append(f"RSI = {rsi_value:.2f}")
            if rsi_value < 30:
                rsi_bias = "BUY"
            elif rsi_value > 70:
                rsi_bias = "SELL"

        # extremos de RSI tem precedencia sobre a tendencia
        # (reversao a media: sobrevendido compra, sobreventa vende)
        if rsi_bias == "BUY":
            return "SUGESTAO_COMPRA", rationale
        if rsi_bias == "SELL":
            return "SUGESTAO_VENDA", rationale
        if trend == "UP":
            return "SUGESTAO_COMPRA", rationale
        if trend == "DOWN":
            return "SUGESTAO_VENDA", rationale
        return "SEM_SUGESTAO", rationale

    def advise(self, symbol: str, indicators: dict | None = None,
               question: str | None = None) -> Advisory:
        """Gera sugestao consultiva com racional, citacao e aviso."""
        created = datetime.now(timezone.utc).isoformat()

        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("symbol obrigatorio")
        symbol = symbol.strip()
        if len(symbol) > 128 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]*", symbol):
            raise ValueError("symbol contem caracteres invalidos")
        if indicators is not None and not isinstance(indicators, dict):
            raise ValueError("indicators deve ser um dicionario")
        if question is not None and (not isinstance(question, str) or not question.strip()):
            raise ValueError("question deve ser texto nao vazio")

        rationale: list = []
        citations: list = []

        # 1) conhecimento (RAG) — citacoes obrigatorias quando ha
        query = question or f"analise {symbol} tendencia indicadores"
        answer = self.rag.answer(query, top_k=2)
        for citation in answer.citations:
            citations.append(
                {
                    "title": citation.title,
                    "source": citation.source,
                    "score": round(citation.score, 4),
                }
            )
        if answer.grounded:
            rationale.append(
                f"Base de conhecimento: {len(answer.citations)} "
                f"trecho(s) citado(s)"
            )
        else:
            rationale.append(
                "Base de conhecimento sem evidencia para a pergunta"
            )

        # 2) regra quantitativa (indicadores vem do QUANT, opcional)
        if indicators:
            suggestion, rule_rationale = self._rule_from_indicators(
                indicators
            )
            rationale.extend(rule_rationale)
        else:
            suggestion = "SEM_SUGESTAO"
            rationale.append("Sem indicadores fornecidos")

        # 3) confianca: base + qualidade aprendida do sinal
        confidence = 0.5
        weights = self.learner.weights()
        signal_key = "ma_cross" if indicators and (
            indicators.get("ma_fast") is not None
        ) else "rsi"
        learned = weights.get(signal_key)
        if learned is not None:
            confidence = 0.4 * confidence + 0.6 * learned
            rationale.append(
                f"Qualidade aprendida do sinal {signal_key}: "
                f"{learned:.3f}"
            )

        advisory = Advisory(
            symbol=symbol.upper(),
            suggestion=suggestion,
            confidence=max(0.0, min(confidence, 1.0)),
            rationale=rationale,
            citations=citations,
            created_at=created,
        )

        # 4) trilhas: memoria (consultiva) — nunca registros financeiros
        self.memory.remember(
            kind="advisory",
            content={
                "symbol": advisory.symbol,
                "suggestion": advisory.suggestion,
                "confidence": advisory.confidence,
            },
            salience=min(advisory.confidence, 1.0),
        )
        return advisory

    def record_outcome(self, advisory: Advisory, outcome_score: float,
                       signal: str = "ma_cross") -> str:
        """Registra o RESULTADO de uma sugestao como evidencia.

        Uso pelo humano/orquestrador APOS o evento; atualiza o ledger
        (e o learner, via learn_from_ledger).
        """
        evidence_id = self.ledger.record(
            claim=(
                f"{advisory.suggestion} para {advisory.symbol} "
                f"(conf={advisory.confidence:.3f})"
            ),
            source="market_advisor",
            confidence=advisory.confidence,
            meta={
                "signal": signal,
                "symbol": advisory.symbol,
                "suggestion": advisory.suggestion,
            },
        )
        self.ledger.evaluate(
            evidence_id,
            outcome_score,
            note="resultado observado apos sugestao",
        )
        return evidence_id
