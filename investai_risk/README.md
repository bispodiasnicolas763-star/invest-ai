# INVEST AI RISK — gestão de risco sobre o Risk Gate existente

Pacote 4 de 5 da arquitetura modular do INVEST AI.

## O que é — e o que NÃO é

Este pacote **não substitui nem duplica** o Risk Gate legado
(`core/risk/manager.py` + `simulation/engine.py`). Ele:

| Módulo | Papel |
|---|---|
| `authorization.py` | `RiskAuthorizationService` — **fachada que DELEGA** ao RiskManager real (mesma chave HMAC, mesma transação) + pre-flight de parâmetros |
| `exposure.py` | `ExposureCalculator` — exposição/concentração **somente leitura** (o enforcement continua no engine) |
| `portfolio.py` | `PortfolioRiskManager` — limites de **carteira** que o legado não tem (máx. posições, concentração, risco aberto, posição sem stop) com pre-flight anti off-by-one |
| `sizing.py` | `atr_position_size`, `kelly_*`, `volatility_position_size` — **sugestão** de tamanho; o cálculo oficial continua `quantidade_calculada` do gate |
| `audit.py` | `RiskAuditLog` — eventos com **cadeia de hash** (tamper-evident), banco próprio |

O gate obrigatório de aberturas simuladas permanece em
`simulation/engine.py::open_position`. Este pacote **não altera limites,
não autoriza operações reais e não grava em registros financeiros.**

## Instalação

**Dependências: NENHUMA externa.** Depende do próprio repositório:
`investai_core` + legado `core.risk.manager`/`simulation.engine`
(duck-typed — sem fork do código).

```bash
# Termux (Android)
pkg install python
cd ~/invest-ai
python -m pytest investai_risk/tests -v
```

## Interfaces de integração

```python
from investai_risk import (
    RiskAuthorizationService, ExposureCalculator,
    PortfolioRiskManager, PortfolioLimits,
    RiskAuditLog, atr_position_size,
)

service = RiskAuthorizationService(engine=engine)   # engine legado real
auth    = service.issue(AuthorizationRequest("BTCUSDT","LONG",100,99.5,1))
service.verify(auth)                                # None = válida
pos_id  = service.authorize_and_open(               # pré-flight -> gate -> open
    "BTCUSDT", "LONG", qty, price, stop)

# portfólio (camada nova, bloqueia com RiskBlockedError legado)
mgr = PortfolioRiskManager(PortfolioLimits(max_open_positions=5))
mgr.require_no_violations(engine, pending_opens=1,
                          pending_notional=qty*price,
                          pending_symbol="BTCUSDT")

# auditoria com cadeia de hash (banco proprio: risk_audit.db)
audit = RiskAuditLog(Database("memory/risk_audit.db"))
audit.record("AUTH_ISSUED", {"asset": "BTCUSDT"})
ok, problems = audit.verify_chain()
```

### Compatibilidade (duck-typed)

A fachada valida a superfície pública por `hasattr` — funciona com:
a main (sem gate → `ValueError` explícito), a branch da sessão, e o
**candidato do PR #1** (mesmos `issue_authorization` /
`verify_authorization` / `evaluate`, mais `get_open_risk_estimate`
opcional — exposto como `ExposureReport.open_risk` quando existe).
Detalhes e proposta de integração: `REPORT.md` §PR_1.

## Segurança

- Guardrail `assert_simulation_only()` em toda emissão.
- Parâmetros validados antes do gate (LONG: stop abaixo da entrada).
- O gate legado é sempre revalidado dentro da transação (dupla checagem).

## Testes

```bash
python -m pytest investai_risk/tests -v   # 61 testes
```
