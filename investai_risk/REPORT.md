> **RELATÓRIO DA IMPLEMENTAÇÃO INICIAL:** conteúdo histórico. Para o estado consolidado, interfaces e limitações atuais, consulte o `README.md` deste pacote, o `CHANGELOG.md` e `docs/ARCHITECTURE_STATUS.md`.

# RELATÓRIO TÉCNICO — INVEST AI RISK

Data: 2026-12-22 · Pacote 4/5 · Versão 0.1.0

## 1. Evidência de testes (executados)

```
$ python -m pytest investai_risk/tests -q
61 passed in 0.42s
```

| Arquivo de teste | Testes |
|---|---|
| test_authorization.py (integração com o gate REAL) | 16 |
| test_portfolio.py (fakes + engine real) | 14 |
| test_audit.py (cadeia de hash) | 12 |
| test_sizing.py | 14 |
| test_exposure.py (fakes + engine real) | 10 |

Cobertura (suíte completa): `exposure.py` 100%, `portfolio.py` 100%,
`audit.py` 97%, `authorization.py` 98%, `sizing.py` 90%.

Pontos críticos cobertos com o **Risk Gate legado real**
(`core.risk.manager` + `simulation.engine`, HMAC + nonce):
`issue→verify→open`; nonce de uso único; nonce forjado →
`ASSINATURA_INVALIDA`; quantidade acima da aprovada →
`RiskAuthorizationError`; guardrail `INVEST_AI_MODE=REAL` →
`ConfigError`; pre-flight de portfólio bloqueia a 2ª posição.

## 2. Features implementadas (status)

| Feature | Status | Evidência |
|---|---|---|
| `RiskAuthorizationService` (fachada delegadora) | **FUNCIONAL** | 16 testes de integração com gate real |
| Validação de parâmetros pré-gate (lados, stop coerente, ttl) | **FUNCIONAL** | `AuthorizationRequest.validate` — 6 casos |
| Guardrail somente-SIMULATION | **FUNCIONAL** | teste com env `REAL` → `ConfigError` |
| Exposição/concentração somente-leitura | **FUNCIONAL** | 10 testes; entry com slippage respeitado (100.05) |
| Compatível com `get_open_risk_estimate` (PR #1) | **FUNCIONAL** | teste com/sem estimador |
| Limites de portfólio (máx posições, concentração, risco aberto, sem stop) | **FUNCIONAL** | bloqueio com `RiskBlockedError` legado (importado, não redefinido) |
| Pre-flight anti off-by-one (`pending_*`) | **FUNCIONAL** | 2ª abertura bloqueada ANTES de abrir |
| `sizing` ATR/Kelly/volatilidade (sugestão) | **FUNCIONAL** | matemática conferida à mão; caps testados |
| `RiskAuditLog` cadeia de hash | **FUNCIONAL** | adulteração de payload → acusa `seq 1`; remoção → `sequencia quebrada` |
| Alterar limites de risco existentes | **NÃO IMPLEMENTADO (por invariante)** | — |
| Autorizar operação real | **DESATIVADO (por invariante)** | — |

## 3. Análise do PR #1 (candidato Risk Gate) e proposta de integração

**PR #1**: `#1 "Transfere pacote candidato Risk Gate corrigido"`
(`arena/61dc5f60-invest-ai` → `main`, OPEN, 16 arquivos).

### 3.1 O que o PR contém (analisado via `gh pr diff` + arquivos)

- A entrega Risk Gate derivada **desta branch** (`arena/70cc7e48`),
  preservada, **mais 7 correções** (`CORRECOES_IMPLEMENTADAS.md`):
  1. `BEGIN IMMEDIATE` antes da revalidação do gate (revalidação +
     nonce + posição na mesma transação);
  2. stop só pode ser **apertado** (não afastado) em posição aberta;
  3. **risco agregado**: reserva do risco-ate-stop de TODAS as
     posições (taxas+slippage); posição sem stop bloqueia novas
     aberturas;
  4. `save_candles` com UPSERT + validação OHLCV;
  5. erros de `monitor_stops` isolados por posição;
  6. precisão de quantidade sem arredondamento prematuro;
  7. testes adversariais adicionais (136 testes declarados).
- Evidência declarada no PR: `python -m unittest discover` → 136
  aprovados em Python 3.13 (**não** Termux/3.14).

### 3.2 Estabilidade de contrato (verificado)

| Superfície | main/branch da sessão | PR #1 |
|---|---|---|
| `RiskManager.issue_authorization(asset, side, entry, stop, quantity, ttl)` | ✓ | ✓ |
| `verify_authorization` → `None` válido / `RiskBlockedError` inválido | ✓ | ✓ |
| `evaluate(entry, stop, daily_loss, side)` → `status`/`quantidade_calculada` | ✓ | ✓ |
| `engine.risk_manager`, `open_position(..., authorization=)` | ✓ | ✓ |
| `engine.get_open_risk_estimate()` | ✗ | **novo** (+144 ln em manager, +1 método no engine) |

### 3.3 Proposta de integração (compatível, sem substituir)

1. **Não forcar nada**: este pacote já é compatível por duck-typing —
   `RiskAuthorizationService` valida `hasattr` e delega; os 61 testes
   passam hoje contra a versão desta branch e usarão a mesma superfície
   no PR #1 (o único método novo é opcional e já é detectado via
   `getattr` em `ExposureCalculator.report` → `ExposureReport.open_risk`).
2. **Ordem sugerida de merge**: (a) revisar/aprovar PR #1 em `main`
   (cabeça `arena/61dc5f60-invest-ai`); (b) esta branch rebaseia em
   `main` e roda `pytest tests/ investai_*/tests tests_integration`
   (suíte atual = 497 testes); (c) só então pensar em consolidação.
   Nada disso pode ser feito por mim sem pedido explícito — `main`
   intocada (confirmado em `gh api`: `main` = `2fe868c`).
3. **Correções do PR não serão descartadas**: elas são *aditivas* ao
   mesmo contrato (as 7 correções não renomeiam nada). Ao rebase,
   manter as correções do PR e re-executar a suíte nova — os testes
   adversariais do PR (lock transacional, reserva de risco, UPSERT de
   candles) devem ser migrados para `tests/` sem duplicar os que já
   existem aqui.
4. **Riscos a vigiar no PR**: (i) validado em 3.13, não 3.14/Termux —
   exige revalidação; (ii) o PR altera `markets/data_feed.py`
   (correções de candles) — verificar impacto nos testes legados de
   mercado; (iii) manter `execution = DESATIVADA` em qualquer merge.

## 4. Limitações conhecidas

1. In-process Python não é barreira inconfundível (introspecção lê a
   chave HMAC, monkeypatch no `_authorize_open`, escrita direta no
   SQLite) — mesma limitação já registrada na fase 3 (R1–R7).
2. `RiskAuditLog` é a prova de adulteração do **próprio** pacote; a
   tabela legada `sim_authorization_usage` não é coberta pela cadeia.
3. Limites de portfólio são pré-flight do chamador; um chamador que
   pule `RiskAuthorizationService` não os sofre (o gate por operação
   continua obrigatório no engine, mas máx-posições é camada nova).
4. `sizing` não é aplicado automaticamente em contas (por design:
   sugestão; o gate mantém `quantidade_calculada`).
5. Estimador de risco aberto (`open_risk`) só existe na versão do
   PR #1 — na atual é `None` (documentado, não mascarado).

## 5. Features não implementadas

- Encadeamento de hash da tabela legada `sim_authorization_usage`.
- Watchdog/monitor 24/7 de stops (continua chamado pelo chamador).
- Agregação multi-conta de portfólio (hoje por conta de simulação).

## 6. Instalação Termux (validação)

```bash
pkg install python
cd ~/invest-ai
python -m pytest investai_risk/tests -v      # esperado: 61 passed
python -m pytest tests_integration -v        # esperado: 11 passed
```
