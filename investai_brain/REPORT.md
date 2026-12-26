> **RELATÓRIO DA IMPLEMENTAÇÃO INICIAL:** conteúdo histórico. Para o estado consolidado, interfaces e limitações atuais, consulte o `README.md` deste pacote, o `CHANGELOG.md` e `docs/ARCHITECTURE_STATUS.md`.

# RELATÓRIO TÉCNICO — INVEST AI BRAIN

Data: 2026-12-22 · Pacote 5/5 · Versão 0.1.0

## 1. Evidência de testes (executados)

```
$ python -m pytest investai_brain/tests -q
82 passed in 1.09s
```

| Arquivo de teste | Testes |
|---|---|
| test_advisor.py | 16 |
| test_knowledge_rag.py | 19 |
| test_evidence_learning.py | 21 |
| test_memory_research.py | 16 |
| test_guardrail.py | 15 |

Cobertura (suíte completa): `advisor.py`, `knowledge.py`, `rag.py`,
`memory.py`, `research.py`, `guardrail.py` todos ≥ 97% na mediana do
pacote; auditoria AST executa sobre os **arquivos reais** do pacote.

## 2. Features implementadas (status)

| Feature | Status | Evidência |
|---|---|---|
| KnowledgeBase + busca TF-IDF/cosseno | **FUNCIONAL** | consulta relevante retorna; irrelevante < 0.15 |
| Chunking por parágrafo + janelas | **FUNCIONAL** | doc de 3 parágrafos → 3 chunks; parágrafo longo partido |
| RAG extrativo com citação | **FUNCIONAL** | resposta literalmente extraída do documento (teste de origem) |
| `SEM_EVIDENCIA` sem fonte (não inventa) | **FUNCIONAL** | base vazia → `grounded=False` |
| ResearchIndexer (.md/.txt) | **FUNCIONAL** | diretório misto indexa só os 2 `.md`; `.csv` → `ValidationError` |
| EvidenceLedger (confiança 0..1 + avaliação) | **FUNCIONAL** | 21 testes; não avaliada = `conf×0.5` (marcado como desconhecido) |
| OutcomeLearner (EMA por sinal, idempotente) | **FUNCIONAL** | 2ª `learn_from_ledger` = 0; `recommend` filtra por limiar |
| ModelRegistry (CANDIDATE→ACTIVE→DEPRECATED) | **FUNCIONAL** | um ACTIVE por tipo; versões incrementais |
| EpisodicMemory (saliência × decaimento) | **FUNCIONAL** | meia-vida: 24h → score cai exatamente 50% (FrozenClock) |
| MarketAdvisor (regra MA+RSI, confiança aprendida) | **FUNCIONAL** | 4 cenários de indicação; confiança 0.8 com peso aprendido |
| Trilhas: memória a cada advisory | **FUNCIONAL** | `recall(kind="advisory")` |
| Guardrail AST do pacote inteiro | **FUNCIONAL** | `audit_package` → 0 violações (arquivos reais) |
| Superfície sem API de execução/risco | **FUNCIONAL** | teste `assertFalse(hasattr(...))` para `authorize`/`open_position`/`set_limit` |
| LLM externo (GPT/local) | **NÃO IMPLEMENTADO** | declarado — ver §5 |

## 3. Invariantes verificados (IA advisory-only)

1. `Advisory.execution == "DESATIVADA"` em todos os testes.
2. Disclaimers obrigatórios presentes (ordem, gate, decisão humana).
3. AST: nenhum módulo do pacote importa `core`, `simulation`,
   `markets`, `config`, `scripts`, `investai_risk`
   (`test_brain_package_has_no_violations` audita os arquivos reais).
4. Matriz de dependências: `investai_brain` só importa
   `investai_core/quant/data` (`tests_integration` — **11 testes ok**).
5. Evidências/auditorias do Brain gravam em **bancos próprios** —
   teste prova separação física (`a1.db` × `a2.db`).

## 4. Limitações conhecidas

1. **Sem LLM**: respostas são extrativas do melhor trecho; raciocínio
   aberto/síntese multi-documento não existe.
2. TF-IDF sem stemmer, sinônimos nem embeddings (recall limitado em
   consultas com palavras flexionadas).
3. `recommend()` é média móvel de resultados — não há teste
   estatístico de significância (amostras pequenas enganam a EMA).
4. O advisor não lê preço/ordem-book direto: depende de indicadores
   entregues pelo chamador (QUANT) — por design da matriz de
   dependências.
5. Memória não tem compactação/deduplicação de eventos idênticos.

## 5. Features não implementadas

- Integração com LLM (API externa ou local) mantendo citação
  obrigatória — arquitetura prevê consumir `RAGPipeline.answer`.
- Embeddings vetoriais (exigiria dependência externa — fora do
  stdlib-first).
- A/B de estratégias com significância estatística.
- Exportação do knowledge base (backup/import).

## 6. Instalação Termux (validação)

```bash
pkg install python
cd ~/invest-ai
python -m pytest investai_brain/tests -v     # esperado: 82 passed
# auditoria de guardrail isolada:
python -c "
from investai_brain import audit_package, __name__
import investai_brain, pathlib
r = audit_package(pathlib.Path(investai_brain.__file__).parent)
print(r['files'], 'arquivos,', len(r['violations']), 'violacoes')  # esperado: 0
"
```
