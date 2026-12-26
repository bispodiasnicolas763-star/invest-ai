"""RAG (Retrieval-Augmented Generation) extrativo e deterministic.

Sem LLM externo: a resposta e montada EXTRATIVAMENTE dos trechos
recuperados, sempre com citacoes. Sem evidencia => resposta
"SEM_EVIDENCIA" (nunca inventa conteudo). Se um LLM for integrado no
futuro, ele so podera consumir este pipeline — nunca pular a citacao.
"""

from dataclasses import dataclass, field
from math import isfinite
from numbers import Real

from investai_brain.knowledge import KnowledgeBase


@dataclass(frozen=True)
class Retrieval:
    chunk_id: str
    doc_id: str
    title: str
    source: str
    score: float
    text: str
    content_hash: str = ""
    source_type: str = "UNSPECIFIED"
    published_at: str | None = None
    effective_from: str | None = None
    effective_until: str | None = None
    trust_tier: str = "UNVERIFIED"
    language: str = "und"
    tags: tuple = ()


@dataclass(frozen=True)
class GroundedAnswer:
    question: str
    answer: str
    grounded: bool
    method: str  # "EXTRATIVO" | "SEM_EVIDENCIA"
    citations: tuple = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "question": self.question,
            "answer": self.answer,
            "grounded": self.grounded,
            "method": self.method,
            "citations": [
                {
                    "chunk_id": c.chunk_id,
                    "title": c.title,
                    "source": c.source,
                    "score": round(c.score, 4),
                    "content_hash": c.content_hash,
                    "source_type": c.source_type,
                    "published_at": c.published_at,
                    "effective_from": c.effective_from,
                    "effective_until": c.effective_until,
                    "trust_tier": c.trust_tier,
                    "language": c.language,
                    "tags": list(c.tags),
                }
                for c in self.citations
            ],
        }


class RAGPipeline:
    """Recuperacao + resposta extrativa com citacao obrigatoria."""

    def __init__(self, knowledge: KnowledgeBase,
                 min_score: float = 0.01, max_answer_chars: int = 600):
        if isinstance(min_score, bool) or not isinstance(min_score, Real):
            raise ValueError("min_score deve ser numerico")
        try:
            min_score = float(min_score)
        except (OverflowError, TypeError, ValueError):
            raise ValueError("min_score deve ser finito") from None
        if not isfinite(min_score) or not 0 <= min_score <= 1:
            raise ValueError("min_score deve estar em [0, 1]")
        if (isinstance(max_answer_chars, bool)
                or not isinstance(max_answer_chars, int)
                or max_answer_chars < 1):
            raise ValueError("max_answer_chars deve ser inteiro >= 1")
        self.knowledge = knowledge
        self.min_score = min_score
        self.max_answer_chars = max_answer_chars

    @staticmethod
    def _validate_query(query: str, top_k: int) -> None:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query deve ser texto nao-vazio")
        if (isinstance(top_k, bool) or not isinstance(top_k, int)
                or not 1 <= top_k <= 100):
            raise ValueError("top_k deve ser inteiro entre 1 e 100")

    def retrieve(self, query: str, top_k: int = 3) -> list:
        self._validate_query(query, top_k)
        results = self.knowledge.search(query, top_k=top_k)
        retrievals = []
        for chunk, score, document in results:
            if score < self.min_score:
                continue
            retrievals.append(
                Retrieval(
                    chunk_id=chunk.id,
                    doc_id=chunk.doc_id,
                    title=document.title if document else "?",
                    source=document.source if document else "?",
                    score=score,
                    text=chunk.text,
                    content_hash=document.content_hash if document else "",
                    source_type=document.source_type if document else "UNSPECIFIED",
                    published_at=document.published_at if document else None,
                    effective_from=document.effective_from if document else None,
                    effective_until=document.effective_until if document else None,
                    trust_tier=document.trust_tier if document else "UNVERIFIED",
                    language=document.language if document else "und",
                    tags=document.tags if document else (),
                )
            )
        return retrievals

    def answer(self, query: str, top_k: int = 3) -> GroundedAnswer:
        """Resposta extrativa; grounded=False quando sem evidencia."""
        self._validate_query(query, top_k)
        retrievals = self.retrieve(query, top_k=top_k)
        if not retrievals:
            return GroundedAnswer(
                question=query,
                answer=(
                    "SEM_EVIDENCIA: nenhum documento da base suporta "
                    "esta pergunta. Nada sera afirmado sem fonte."
                ),
                grounded=False,
                method="SEM_EVIDENCIA",
                citations=(),
            )

        # resposta = melhor trecho (recorte no limite declarado)
        best = retrievals[0]
        text = best.text.strip()
        if len(text) > self.max_answer_chars:
            text = text[: self.max_answer_chars].rstrip() + " ..."

        return GroundedAnswer(
            question=query,
            answer=text,
            grounded=True,
            method="EXTRATIVO",
            citations=tuple(retrievals),
        )
