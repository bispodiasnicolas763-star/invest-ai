# INVEST AI — Pacotes Modulares (entrega consolidada)

Data: 2026-12-22 · Branch `arena/70cc7e48-invest-ai` · `main` **intocada** (`2fe868c`)

Esta entrega constrói os **5 pacotes modulares** pedidos na missão,
com implementação real + testes executados + relatório por pacote +
instruções Termux. **Nenhum pacote é pasta vazia.**

---

## 1. Visão geral

| Pacote | Escopo | LOC (src) | Testes | Cobertura* |
|---|---|---|---|---|
| `investai_core/` | config/ambiente, DB+migrations, logs/erros/monitoring, contratos | 679 | **54** | ≥95% |
| `investai_data/` | providers, adaptadores multi-market, normalização OHLCV, controle de qualidade, cache | 992 | **65** | 93–100% |
| `investai_quant/` | indicadores, estratégias, backtest, métricas, walk-forward, custos | 1128 | **89** | 97–100% |
| `investai_risk/` | fachada do Risk Gate, exposição, portfólio, sizing, auditoria com hash | 794 | **61** | 90–100% |
| `investai_brain/` | knowledge+RAG, pesquisa, evidências, aprendizado, memória, modelos, advisor | 1526 | **82** | ≥97% |
| `tests_integration/` | contratos entre módulos + matriz de dependências | 462 | **11** | — |

\* Medida com `pytest --cov` na suíte completa.

### Evidência final de testes (executada)

```
$ python -m pytest tests/ investai_core/tests investai_data/tests \
    investai_quant/tests investai_risk/tests investai_brain/tests \
    tests_integration -q
497 passed, 51 subtests passed in 3.58s

$ for t in test_market test_risk test_risk_advanced test_strategy_lab; do
    PYTHONPATH=. python tests/$t.py ; done
test_market exit=0 · test_risk exit=0 · test_risk_advanced exit=0 · test_strategy_lab exit=0

$ (por pacote) 54 · 65 · 89 · 61 · 82 · 11 passed — todos zero falhas
```

- **135 testes legados** (da fase 3) continuam passando — nada foi
  enfraquecido; nenhum arquivo funcional do legado foi sobrescrito.
- Cobertura agregada dos 5 pacotes: **98%** (4453 linhas, 102 não
  cobertas — majoritariamente caminhos de rede não exercitáveis).

## 2. Dependências

| Pacote | Runtime | Testes |
|---|---|---|
| todos | **nenhuma externa** (stdlib) | `pytest` |
| `investai_risk` | + legado `core.risk.manager`/`simulation.engine` (duck-typed) | idem |
| `investai_data` | rede externa opcional (KuCoin/Binance via `urllib`) | idem (rede testada por injeção de falha) |

Nenhuma credencial/chave no código; nenhum `requirements.txt` de
runtime com terceiros.

## 3. Contratos entre módulos (matriz auditada)

```
investai_core   -> (legado: somente config.settings)
investai_data   -> investai_core
investai_quant  -> investai_core
investai_risk   -> investai_core + legado (core, simulation)
investai_brain  -> investai_core + investai_quant + investai_data
```

- `tests_integration/test_dependency_matrix.py` falha se algum pacote
  importar fora da matriz (7 testes) — **executado, ok**.
- Cadeia real exercitada (`test_data_quant_risk.py`,
  `test_full_chain.py`, 4 testes): **DATA**(100–120 barras sintéticas
  validadas) → **QUANT**(indicadores + backtest) → **RISK**(abertura
  simulada aprovada pelo gate HMAC real) → **BRAIN**(sugestão com
  citação + evidência + aprendizado + memória) → auditoria hash
  íntegra.

## 4. Segurança (invariantes mantentes)

- Execução financeira real **DESATIVADA** — `AppConfig` recusa qualquer
  modo ≠ `SIMULATION`; guardrail `assert_simulation_only` em toda
  emissão do RISK.
- **Risk Gate obrigatório**: o RISK delega ao gate legado; aberturas
  do fluxo novo passam por `issue_authorization` →
  `open_position(authorization=)` (dupla checagem na transação).
- **IA advisory-only**: BRAIN não importa `core/simulation/markets/
  config/scripts/investai_risk` (guardrail AST + matriz, testados);
  `Advisory.execution="DESATIVADA"`; sem métodos de autorizar/limitar.
- Limites de risco não alterados; `main` não modificada; nada do
  legado sobrescrito (todos os novos arquivos são adicionições).

## 5. PR #1 (Risk Gate corrigido) — resumo da análise

- PR **OPEN**: `#1` head `arena/61dc5f60-invest-ai` → `main`;
  deriva desta entrega + **7 correções** (transação `BEGIN IMMEDIATE`,
  stop só aperta, risco agregado até-stop, UPSERT de candles,
  isolamento do monitor, precisão de quantidade, testes adversariais).
- Contrato público **idêntico** ao desta branch (verificado por leitura
  dos arquivos do PR): os 61 testes do RISK são compatíveis com as
  duas versões; único método novo (`get_open_risk_estimate`) já é
  detectado opcionalmente (`ExposureReport.open_risk`).
- **Proposta** (detalhe em `investai_risk/REPORT.md` §3): revisar o
  PR em `main` → rebase desta branch → rodar suíte completa (497) →
  migrar testes adversariais do PR sem duplicar → revalidar em
  Termux/3.14. Nada foi mergeado (exige pedido explícito).

## 6. Instruções Termux (validação completa)

```bash
pkg install python git          # Python 3.14.x do Termux
git clone <repo> && cd invest-ai
python -m pip install pytest    # unico pacote de teste

# 1) pacotes isolados (um a um, para auditoria independente)
python -m pytest investai_core/tests  -v   # 54
python -m pytest investai_data/tests  -v   # 65
python -m pytest investai_quant/tests -v   # 89
python -m pytest investai_risk/tests  -v   # 61
python -m pytest investai_brain/tests -v   # 82

# 2) contratos entre modulos
python -m pytest tests_integration -v      # 11

# 3) regressao do legado
python -m pytest tests/ -q                 # 135 + 51 subtests
PYTHONPATH=. python tests/test_market.py   # exit 0 (demais 3 iguais)

# 4) cobertura (opcional)
python -m pip install pytest-cov
python -m pytest tests/ investai_*/tests tests_integration \
  --cov=investai_core --cov=investai_data --cov=investai_quant \
  --cov=investai_risk --cov=investai_brain -q        # 98%
```

## 7. Problemas conhecidos / pendências

1. **Rede externa** (KuCoin/Binance) não exercitável neste sandbox —
   validação real com rede obrigatória antes do uso em produção
   (comando no `investai_data/REPORT.md` §6).
2. **PR #1 não mergeado** (aguarda decisão do usuário; ver §5).
3. Backtest sem `SHORT` (QUANT §5); sem LLM no Brain (BRAIN §5);
   auditoria da tabela legada `sim_authorization_usage` fora da cadeia
   de hash (RISK §5).
4. Migrações em paralelo não serializadas entre processos (CORE §3).
5. Validação final **Termux/Python 3.14** ainda não executada (ambiente
   Android do usuário) — comandos prontos na §6.

## 8. Status por recurso (resumo FUNCIONAL / SIMULADO / PENDENTE)

- **FUNCIONAL**: tudo que está na coluna de features dos REPORTs
  (config, migrations, logs, contratos, validadores, cache, backtest,
  métricas, walk-forward, fachada do gate, portfólio, sizing,
  auditoria hash, RAG, evidências, aprendizado, memória, advisor,
  guardrails).
- **SIMULADO**: fonte `synthetic` de dados (marcada `simulated=True`);
  aberturas sempre em contas de simulação (`MODE=SIMULATION`).
- **PENDENTE**: itens da §8 de cada REPORT (short no backtest, LLM,
  streaming websocket, otimização de hiperparâmetros, watchos 24/7,
  export do knowledge base — lista completa em `investai_*/REPORT.md`).
