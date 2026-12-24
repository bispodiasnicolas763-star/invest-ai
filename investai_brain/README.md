# INVEST AI BRAIN — camada consultiva de pesquisa e aprendizado

Pacote 5 de 5 da arquitetura modular do INVEST AI.

## O que é

| Módulo | Responsabilidade |
|---|---|
| `knowledge.py` | `KnowledgeBase` — documentos/chunks + busca **TF-IDF/cosseno** |
| `rag.py` | `RAGPipeline` — resposta **extrativa com citação**; sem evidência → `SEM_EVIDENCIA` (nunca inventa) |
| `research.py` | `ResearchIndexer` — indexa `.md`/`.txt` do próprio repositório |
| `evidence.py` | `EvidenceLedger` — afirmação + fonte + confiança + avaliação de resultado |
| `learning.py` | `OutcomeLearner` — EMA de qualidade por sinal, **idempotente**; `recommend()` = recomendação, nunca ordem |
| `model_management.py` | `ModelRegistry` — cards + ciclo `CANDIDATE→ACTIVE→DEPRECATED` |
| `memory.py` | `EpisodicMemory` — saliência × decaimento (relógio injetado) |
| `advisor.py` | `MarketAdvisor` — sugestão com racional, citação, confiança e disclaimers |
| `guardrail.py` | Auditoria **AST**: o pacote inteiro não pode importar `core`, `simulation`, `markets`, `config`, `scripts`, `investai_risk` |

## Invariantes (I3 — IA advisory-only)

- `Advisory.execution == "DESATIVADA"` sempre; disclaimers obrigatórios.
- O advisor **não possui** métodos `authorize*`, `open_position`,
  `record_trade`, `set_limit` (testado).
- Guardrail AST falha o teste se qualquer import proibido aparecer.

## Instalação

**Dependências: NENHUMA externa** (sem LLM — ver limitações).

```bash
# Termux (Android)
pkg install python
cd ~/invest-ai
python -m pytest investai_brain/tests -v
```

## Interfaces de integração

```python
from investai_brain import (
    KnowledgeBase, RAGPipeline, ResearchIndexer,
    EvidenceLedger, OutcomeLearner, ModelRegistry,
    EpisodicMemory, MarketAdvisor, audit_package,
)

kb = KnowledgeBase(Database("memory/brain.db"))
ResearchIndexer(kb).index_file("RELATORIO_RISK_GATE.md")

advisor = MarketAdvisor(
    knowledge=kb, ledger=EvidenceLedger(db),
    learner=OutcomeLearner(db), memory=EpisodicMemory(db),
)
advice = advisor.advise("BTCUSDT", indicators={
    "ma_fast": ..., "ma_slow": ..., "rsi": ...,
})   # -> Advisory(suggestion, confidence, rationale, citations, ...)
advisor.record_outcome(advice, outcome_score=0.9)   # alimenta o learner
```

O Brain importa apenas `investai_core`, `investai_quant`,
`investai_data` (matriz de dependências auditada em
`tests_integration/test_dependency_matrix.py`).

## Limitações conhecidas

- **Sem LLM externo**: respostas são extrativas dos documentos da base.
- Busca TF-IDF sem stemmer/ sinônimos (limitação declarada).
- `recommend()` é estatístico (EMA), não otimização de portfólio.

## Testes

```bash
python -m pytest investai_brain/tests -v   # 82 testes
```
