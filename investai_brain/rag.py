"""RAG (Retrieval-Augmented Generation) extrativo e deterministic.

Sem LLM externo: a resposta e montada EXTRATIVAMENTE dos trechos
recuperados, sempre com citacoes. Sem evidencia => resposta
"SEM_EVIDENCIA" (nunca inventa conteudo). Se um LLM for integrado no
futuro, ele so podera consumir este pipeline — nunca pular a citacao.
"""

from dataclasses import dataclass, field

from investai_brain.knowledge import KnowledgeBase


@dataclass(frozen=True)
class Retrieval:
    chunk_id: str
    doc_id: str
    title: str
    source: str
    score: float
    text: str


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
                }
                for c in self.citations
            ],
        }


class RAGPipeline:
    """Recuperacao + resposta extrativa com citacao obrigatoria."""

    def __init__(self, knowledge: KnowledgeBase,
                 min_score: float = 0.01, max_answer_chars: int = 600):
        if min_score < 0:
            raise ValueError("min_score deve ser >= 0")
        self.knowledge = knowledge
        self.min_score = min_score
        self.max_answer_chars = max_answer_chars

    def retrieve(self, query: str, top_k: int = 3) -> list:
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
                )
            )
        return retrievals

    def answer(self, query: str, top_k: int = 3) -> GroundedAnswer:
        """Resposta extrativa; grounded=False quando sem evidencia."""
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
