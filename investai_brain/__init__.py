"""INVEST AI BRAIN — camada consultiva de pesquisa e aprendizado.

Pacote 5 de 5 da arquitetura modular do INVEST AI.

Responsabilidades:
- Base de conhecimento + RAG (recuperacao com citacao de fontes)
- Pesquisa/indexacao de documentos do proprio projeto
- Registro e avaliacao de evidencias (evidence ledger)
- Aprendizado baseado em resultados (signal stats + recomendacoes)
- Memoria episodica e gerenciamento de modelos (registry)
- Advisory IA: SUGESTOES com evidencia — NUNCA autorizacao.

INARIANTES DE SEGURANCA (I3):
- O Brain NUNCA autoriza operacoes reais, NUNCA altera limites de
  risco e NUNCA grava em registros financeiros.
- `guardrail.py` verifica por AST que NENHUM modulo do pacote importa
  simulation/, core/ (risk/decision), markets/, config/, scripts/ ou
  investai_risk — a IA fica fisicamente separada da execucao.
- Recursos: advisory = FUNCIONAL (regras deterministicas + citacao);
  LLM externo = NAO IMPLEMENTADO (declarado); aprendizado = FUNCIONAL
  (estatistica de sinais, deterministica).
"""

from investai_brain.advisor import Advisory, MarketAdvisor
from investai_brain.evidence import Evidence, EvidenceLedger
from investai_brain.guardrail import (
    audit_package,
    check_imports,
    FORBIDDEN_MODULES,
)
from investai_brain.knowledge import Chunk, Document, KnowledgeBase
from investai_brain.learning import OutcomeLearner
from investai_brain.memory import EpisodicMemory
from investai_brain.model_management import ModelCard, ModelRegistry
from investai_brain.rag import GroundedAnswer, RAGPipeline, Retrieval
from investai_brain.research import ResearchIndexer

__version__ = "0.2.0"

__all__ = [
    "Advisory",
    "Chunk",
    "Document",
    "Evidence",
    "EvidenceLedger",
    "EpisodicMemory",
    "FORBIDDEN_MODULES",
    "GroundedAnswer",
    "KnowledgeBase",
    "MarketAdvisor",
    "ModelCard",
    "ModelRegistry",
    "OutcomeLearner",
    "RAGPipeline",
    "ResearchIndexer",
    "Retrieval",
    "__version__",
    "audit_package",
    "check_imports",
]
