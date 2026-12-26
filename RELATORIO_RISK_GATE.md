> **HISTÓRICO / CONTEXTO ANTERIOR:** auditoria original do Risk Gate. Para as correções consolidadas e a contagem de testes vigente, consulte `RELATORIO_PROGRESSO_INTEGRAL.md` e `TEST_RESULTS.txt`.

# RELATÓRIO TÉCNICO — RISK GATE NO SIMULATIONENGINE (L0)

**Projeto:** INVEST AI · **Estado:** SIMULATION · **Execução real:** DESATIVADA
**Commit de referência:** `2fe868c` · **Data:** 2026-12-22
**Suíte final:** **135 testes aprovados + 51 subtestes aprovados** (ver `TEST_RESULTS.txt`)

---

## 1. Falha original

O `CentralOrchestrator` avaliava o risco (`RiskManager.evaluate`) antes de abrir
posição, mas **o `SimulationEngine.open_position()` aceitava qualquer chamada
direta**, sem exigir aprovação alguma:

```python
# ANTES: qualquer código podia fazer isto e abrir posição sem risco:
engine.open_position("BTCUSDT", "LONG", 20, 100)   # sem gate
```

Consequências verificadas na auditoria (riscos §7.2 do relatório de
auditoria):

1. **O gate vivia só na orquestração** — não na fronteira de abertura.
   Qualquer chamador direto (passado, futuro, script, teste, código novo)
   escapava do limite diário de perda, do risco por operação e da
   dimensionamento por exposição.
2. O `SimulationEngine` validava apenas **exposição** e **caixa** — nunca o
   **limite diário de perda**, que existia exclusivamente no `RiskManager`.
3. Não havia vínculo entre "o que foi aprovado" e "o que foi executado":
   quantities, ativos, lados, preços e stops aprovados poderiam ser
   arbitrariamente diferentes na execução.

---

## 2. Arquitetura adotada

**Gate na fronteira + autorização assinada de uso único + revalidação ao vivo.**

```
 EMITIR (RiskManager)                        CONSUMIR (SimulationEngine)
┌────────────────────────────────┐          ┌─────────────────────────────────────┐
│ issue_authorization(...)       │          │ open_position(..., authorization)   │
│  1. evaluate() com estado ATUAL│  Risk    │  1. validação de parâmetros (pré)   │
│  2. bloqueio ⇒ RiskBlockedError│  Auth    │  2. _authorize_open (FAIL-CLOSED):  │
│  3. quantity = min(pretendida,  │ ───────► │     • RiskManager presente?         │
│     máxima aprovada)           │  objeto  │     • tipo + HMAC (chave do emitente)│
│  4. dataclass frozen + HMAC-   │ assinado │     • conta / ativo / lado / stop   │
│     SHA256 (chave secreta por  │          │       / preço (tol. 1%) / quantidade│
│     instância) + nonce + TTL   │          │     • parâmetros de risco e custos  │
└────────────────────────────────┘          │     • nonce não utilizado (1× só)   │
                                            │  3. REVALIDAÇÃO: evaluate() com     │
                                            │     saldo/exposição/PnL diário      │
                                            │     ATUAIS da conta                 │
                                            │  4. transação única: nonce + caixa +│
                                            │     posição + evento (ou NADA)      │
                                            └─────────────────────────────────────┘
```

Decisões de projeto:

| Decisão | Justificativa |
|---|---|
| **Gate dentro de `open_position`** (não só no orquestrador) | Requisito 2: a proteção precisa estar na fronteira, não no chamador |
| **Autorização assinada (HMAC), não `approved=True` nem dict** | Requisitos 2–3: um booleano/dict é forjável em uma linha; um dict modificado invalida a assinatura |
| **Nonce de uso único persistido em SQLite** | Requisito 6: elimina reutilização, inclusive entre reinícios do processo |
| **Revalidação ao vivo no momento da abertura** | Requisito 5: aprovação antiga não sobrevive a mudança de saldo/exposição/PnL diário |
| **Clamp da quantidade na emissão** (`min(pretendida, máxima)`) | Requisito 7: a autorização carrega um teto; o motor recusa qualquer quantidade acima dele (e também acima da revalidação) |
| **Cadeia de erros: `RiskBlockedError` (emissão) → `RiskAuthorizationError(SimulationError)` (motor)** | `RiskAuthorizationError` herda de `SimulationError`: todos os bloqueios do motor continuam compatíveis com os testes legados `assertRaises(SimulationError)` |
| **Chave HMAC por instância do `RiskManager`** | O orquestrador reutiliza o `risk_manager` do próprio motor — mesma instância, mesma chave, sem troca de chaves |
| **Tolerância de preço 1%** | O mercado pode se mover entre emissão e abertura; o tamanho final é sempre limitado pela revalidação |

---

## 3. Barreira implementada (camadas)

Toda abertura passa, **nesta ordem**, por (código em `simulation/engine.py::_authorize_open`):

1. **Fail-closed:** sem `RiskManager` ativo ⇒ bloqueio (`RiskManager nao configurado`).
2. **Autorização obrigatória:** `None` ou objeto de outro tipo (dict etc.) ⇒ bloqueio.
3. **Conta:** `authorization.account_name == engine.account_name` (isolamento de contas).
4. **Integridade:** HMAC-SHA256 sobre os 16 campos canônicos, verificado com a chave
   do emitente (`hmac.compare_digest`) + versão + expiração (`TTL` padrão 60 s, máx. 600 s).
5. **Correspondência exata:** ativo, lado, stop (igualdade exata), preço
   (±1% de `entry_ref`), **quantidade ≤ aprovada** (ε = 1e-9).
6. **Parâmetros aplicáveis:** `fee_rate`, `slippage_rate`, `trade_risk_pct`,
   `daily_loss_pct`, `max_exposure_pct` e `capital` devem ser idênticos aos da emissão
   (config alterada depois ⇒ bloqueio).
7. **Nonce:** pré-verificação fora da transação **e** re-verificação dentro dela
   (corrida fechada); inserido na mesma transação da posição.
8. **Revalidação ao vivo:** `RiskManager.evaluate()` com o estado atual
   (PnL diário realizado, caixa, exposição reservada) ⇒ `APROVADO` **e**
   `quantidade ≤ máxima` recalculada.
9. **Atomicidade:** `BEGIN IMMEDIATE` → nonce → caixa → posição → evento → commit;
   qualquer exceção ⇒ rollback (sem posições/eventos parciais, sem nonce consumido).

Defesa em profundidade preservada: as checagens internas de exposição/caixa do
`SimulationEngine` continuam ativas **dentro** da transação (inalteradas).

---

## 4. Arquivos modificados / novos

| Arquivo | Tipo | Mudança |
|---|---|---|
| `core/risk/manager.py` | modificado | `RiskAuthorization` (dataclass frozen), `RiskBlockedError`, `_authorization_key`, `issue_authorization()`, `verify_authorization()`, payload/HMAC (+192 linhas) |
| `simulation/engine.py` | modificado | `RiskAuthorizationError(SimulationError)`, `_risk_manager` + property, tabela `sim_authorization_usage`, método `_authorize_open`, `authorization=` em `open_position`, nonce na transação (+211 linhas) |
| `core/orchestrator/engine.py` | modificado | reutiliza `simulation_engine.risk_manager`; emite autorização e passa `authorization=` na abertura (+32/−) |
| `tests/test_simulation_engine.py` | adaptado | helper `authorized_open` + chamadas via fluxo autorizado; 3 ajustes documentados (§5) |
| `tests/test_simulation_stops.py` | adaptado | helper + fixture SQL de posição legada sem stop (1 teste) |
| `tests/test_risk_simulation_integration.py` | adaptado | helper `authorized_open` |
| `tests/test_orchestrator_simulation.py` | adaptado | `FakeRiskManager.issue_authorization()` (double de teste) |
| **`tests/test_risk_gate.py`** | **NOVO** | 25 testes cobrindo os 13 cenários obrigatórios + integração |

**Não alterados:** `config/settings.py` (nenhum parâmetro de risco mudou),
`core/intelligence/*`, `core/decision/*`, `markets/*`, demais testes.
**Sem dependências novas:** apenas stdlib (`hmac`, `hashlib`, `json`,
`secrets`, `time`, `dataclasses`) — compatível com Python 3.14/Termux.
**Banco:** nenhuma tabela existente alterada, nenhum dado apagado, nenhuma
migração executada. A tabela sidecar `sim_authorization_usage` é criada pelo
**mesmo mecanismo idempotente `CREATE TABLE IF NOT EXISTS`** já usado pelo
próprio motor (precedente: `sim_equity_snapshots` e a coluna `stop_price`).

---

## 5. Testes executados

**Saída real completa em `TEST_RESULTS.txt`.** Resumo:

```
$ pytest tests/ -v
=================== 135 passed, 51 subtests passed in 1.43s ====================

Testes-script (execução direta): test_market, test_risk,
test_risk_advanced, test_strategy_lab → exit=0 nos 4

Cobertura (coverage):  TOTAL 1007 stmts, 217 miss, 78%
  core/risk/manager.py      91%
  simulation/engine.py      92%
  core/orchestrator/engine.py 63%
```

- **110 testes antigos preservados e aprovados** (todos os valores contábeis
  originais intactos: `entry_price 100.05`, `net_pnl 9.685005`, exposição,
  stops, snapshots, marcação a mercado, isolamento de contas…).
- **25 testes novos** (`tests/test_risk_gate.py`), cobrindo todos os cenários
  obrigatórios:

| Cenário obrigatório | Teste |
|---|---|
| abertura sem RiskManager | `test_open_without_risk_manager_fails_closed` |
| contornar por chamada direta | `test_open_without_authorization_is_rejected`, `test_plain_dict_authorization_is_rejected`, `test_tampered_authorization_is_rejected` |
| quantidade superior à autorizada | `test_quantity_above_authorized_is_rejected` |
| ativo diferente | `test_asset_mismatch_is_rejected` |
| lado diferente | `test_side_mismatch_is_rejected` |
| preço diferente | `test_price_outside_tolerance_is_rejected` (+ `…_inside_tolerance_is_accepted`) |
| stop inválido | `test_missing_stop_is_rejected`, `test_stop_mismatch_is_rejected`, `test_issuance_rejects_invalid_stop` |
| autorização reutilizada | `test_authorization_cannot_be_reused`, `test_expired_authorization_is_rejected` |
| autorização de outra conta | `test_authorization_from_other_account_is_rejected` |
| alteração de saldo/exposição antes da abertura | `test_exposure_change_before_open_is_rejected`, `test_daily_loss_change_before_open_is_rejected` |
| rejeição por limite diário | `test_daily_loss_blocks_issuance` (+ estado alterado acima) |
| rejeição por limite de exposição | `test_exposure_limit_blocks_issuance` |
| falha sem gravação parcial | `test_failed_validation_leaves_no_partial_state` |
| extras | custos consistentes, config de custos/riscos obsoleta, integração orquestrador→motor |

**Adaptações dos testes antigos (transparentes, nenhuma asserção enfraquecida):**
1. Todas as aberturas legítimas passaram pelo helper `authorized_open`
   (emissão + abertura); nenhuma asserção contábil alterada.
2. `test_exposure_limit`: 1ª abertura `4 → 1` unidade — o teto efetivo passou a
   ser o limite de risco (20%, `MAX_EXPOSURE_PERCENT`), que vincula antes do teto
   de 50% do motor; a 2ª abertura continua sendo **rejeitada** (`SimulationError`).
3. `test_mark_to_market_multiple_positions`: 2ª posição `1 → 0.5` (mesmo motivo:
   teto de exposição do risco entre duas posições na mesma conta).
4. `test_positions_without_stop_are_reported`: cria a posição autorizada e **zera
   o stop por SQL** — fixture de dado legado para exercer o monitor de stops
   (mesmo padrão de fixture direta já usado em `test_simulation_daily_pnl`).

---

## 6. Limitações conhecidas (segurança em processo Python único)

O requisito pede honestidade sobre o que esta barreira **não** garante:

1. **Não existe barreira infalsificável dentro do mesmo processo.** Um atacante
   com execução de código no mesmo interpreter pode: ler `engine._risk_manager._authorization_key`
   e forjar HMACs; chamar `engine.open_position.__wrapped__`/métodos privados;
   monkeypatchar `_authorize_open`/`verify_authorization`; escrever direto no
   SQLite. **Isto está fora do alcance de qualquer design em Python puro** — a
   fronteira real de segurança é o processo/sistema operacional, não a linguagem.
2. O que a barreira **garante** eleva substancialmente o custo do bypass:
   não é mais uma chamada direta ingênua; exige introspecção deliberada de
   segredos privados ou adulteração do banco — efeitos *auditáveis* e
   testáveis, não magia.
3. **TTL de 60 s** (máx. 600 s): autorizações têm janela curta; relógio do
   sistema não é atestado (fora de escopo: timestamp confiável).
4. **Corrida entre emissão e abertura** é tratada por revalidação + nonce na
   transação, mas `BEGIN IMMEDIATE` serializa apenas conexões SQLite cooperativas.
5. **Tolerância de preço de 1%** permite abertura a preço levemente diferente
   do aprovado; o limite de quantidade é sempre revalidado ao valor atual.
6. **`RiskAuthorization` é um dataclass** — imutável por convenção
   (`frozen=True`), não por segurança de processo (ver item 1).

---

## 7. Riscos ainda pendentes

| # | Risco | Status | Encaminhamento sugerido |
|---|---|---|---|
| R1 | Bypass por introspecção/monkeypatch em-processo (§6.1) | **Aceito, documentado** | Nível de processo isolado (L5+ da spec: processo separado para execution) |
| R2 | Escrita direta no SQLite forjando `sim_positions` | Aceito | Auditoria/hash-chain (`audit_log` previsto na spec, L5) |
| R3 | Limite diário **ainda não** é trava dentro do `close`/outros caminhos de escrita | Parcialmente coberto (dupla trava na abertura) | Replicar trava em qualquer caminho futuro que mova caixa |
| R4 | O teste legado de teto de exposição do motor (50%) ficou inatingível via API pública | Aceito (defesa em profundidade permanece no código) | Teste de contrato interno futuro, se a spec L3 definir injetor de config |
| R5 | Orquestrador: falha entre `evaluate` e `issue_authorization` (janela de corrida) | Mitigada (emissão reavalia; exceção ⇒ `BLOQUEADA_NA_ABERTURA`) | Monitorar em L5 |
| R6 | `decisions`/nonce crescem sem retenção | Conhecido (já apontado na auditoria) | Política de retenção (spec L1/D1.2) |
| R7 | Sem CI no repositório atual | Conhecido | L0 da spec (pytest+ruff+guardrails) — os 135 testes são a base |

---

## 8. Conformidade com os requisitos

| Req | Status | Evidência |
|---|---|---|
| 1. Nenhuma abertura sem validação efetiva do RiskManager | ✅ | Gate em `open_position`; testes `…_without_authorization`, `…_without_risk_manager` |
| 2. Sem booleano `approved=True` | ✅ | Autorização estruturada assinada (HMAC) |
| 3. Sem dict fabricável | ✅ | `isinstance(RiskAuthorization)` + assinatura; testes dict/forjado |
| 4. Correspondência exata (conta/ativo/lado/quantidade/preço/stop/parâmetros) | ✅ | `_authorize_open`; testes 1:1 por campo |
| 5. Revalidação no momento da abertura | ✅ | `evaluate()` ao vivo + testes de estado alterado |
| 6. Sem reutilização de autorizações | ✅ | Nonce único em SQLite + TTL; teste de reuso/expirada |
| 7. Quantidade ≤ aprovada | ✅ | Teto na emissão **e** na revalidação |
| 8. Custos consistentes risco↔execução | ✅ | `fee/slippage` assinados e conferidos; teste `costs_are_consistent…` |
| 9. Stop obrigatório quando o risco exige | ✅ | Gate exige stop; `RiskManager` sempre exige stop |
| 10. Isolamento entre contas | ✅ | Conta na autorização + chave por instância; teste cross-account |
| 11. Sem gravação parcial em falha | ✅ | Validações pré-transação + `BEGIN IMMEDIATE`; teste de contagens |
| 12. Sem dependências externas novas | ✅ | Apenas stdlib |
| Compatibilidade (LONG/SHORT, fechamento, taxas, slippage, exposição, saldo, PnL, stops, MTM, snapshots, SQLite, contas) | ✅ | 110 testes legados aprovados com asserções intactas |
| Execução real permanece desativada | ✅ | Nenhum módulo de corretora; `execution: "DISABLED"` preservado; banner/relatórios inalterados |
| Suíte completa executada com resultado real | ✅ | `TEST_RESULTS.txt` — 135 passed + 51 subtests |

---

*Artefatos desta entrega: `PATCH.diff` (8 arquivos), `TEST_RESULTS.txt`
(saída real), este relatório, e os arquivos completos modificados/novos no ZIP.*
