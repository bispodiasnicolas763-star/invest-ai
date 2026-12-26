# INVEST AI BRAIN — pesquisa e apoio consultivo

Camada consultiva deterministica, sem capacidade de autorizacao ou execucao.

| Modulo | Funcao |
|---|---|
| `knowledge.py` / `research.py` | Base documental com chunks, SHA-256, deduplicacao opcional, metadados de procedencia e validade temporal |
| `rag.py` | Recuperacao extrativa com citacoes que incluem hash/procedencia; sem evidencia, retorna estado explicito |
| `evidence.py` | Registro de hipotese, fonte, confianca e avaliacao posterior |
| `learning.py` | Aprendizado EMA de qualidade, com eventos idempotentes |
| `memory.py` | Memoria episodica com decaimento e relogio injetavel |
| `model_management.py` | Registry e ciclo de vida de modelos |
| `advisor.py` | Parecer consultivo com racional, confianca, validacao de simbolos/indicadores |
| `guardrail.py` | Auditoria AST que impede dependencias de execucao/risco proibidas |

## Governanca do conhecimento

`KnowledgeBase.add_document(..., metadata=...)` aceita `source_type`, `published_at`, `effective_from`, `effective_until`, `trust_tier`, `language`, `tags` e `extra`. Datas exigem fuso horario. `trust_tier` e um rotulo editorial (`UNVERIFIED`, `LOW`, `MEDIUM`, `HIGH`), nao uma pontuacao nem verificacao automatica de confiabilidade. A busca padrao consulta apenas documentos `CURRENT` dentro da janela de validade. Documentos podem ser superseded ou retracted; RAG deixa de recupera-los por padrao. SHA-256 identifica o conteudo bruto, e `deduplicate=True` faz verificacao/insercao sob `BEGIN IMMEDIATE`.

## Limites

Nao ha LLM local ou em nuvem integrado. Busca e TF-IDF/cosseno e RAG extrativo; `recommend()` e estatistico, nao previsao nem otimizacao robusta. A camada nao emite ordens nem modifica limites.

```bash
python -m pytest investai_brain/tests -q
```
