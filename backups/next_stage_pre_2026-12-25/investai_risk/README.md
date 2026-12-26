# INVEST AI RISK — risco, exposição e stress testing

Camada de risco consultiva e de pré-flight. O Risk Gate obrigatório de abertura simulada permanece no `core/risk/manager.py` e `simulation/engine.py`; este pacote não habilita negociação real.

## Capacidades

| Módulo | Responsabilidade |
|---|---|
| `authorization.py` | Fachada que delega autorização HMAC ao Risk Manager legado e verifica parâmetros de risco |
| `exposure.py` | Exposição, concentração, posições sem stop e risco agregado somente leitura |
| `portfolio.py` | Pré-flight com posições, notional e risco pendentes; concentração e limites de carteira |
| `sizing.py` | Sugestões de quantidade por ATR, volatilidade e Kelly; não substituem o dimensionamento do gate |
| `audit.py` | Log de auditoria com cadeia de hash e gravações serializadas |
| `stress.py` | Cenários hipotéticos LONG/SHORT por ativo, com fallback explícito `*` e detecção de capital comprometido |

## Exemplo de stress

```python
from investai_risk import PortfolioStressTester

report = PortfolioStressTester().run(
    positions=engine.list_open_positions(),
    scenarios={
        "risk_off": {"BTCUSDT": -0.25, "ETHUSDT": -0.35},
        "market_shock": {"*": -0.20},
        "short_squeeze": {"*": 0.30},
    },
    capital=engine.get_account()["initial_balance"],
)
for scenario in report.results:
    print(scenario.scenario, scenario.pnl, scenario.stressed_equity)
```

Os choques são retornos percentuais em decimal. Ausência de choque por ativo causa erro, em vez de assumir zero. O modelo é linear de primeira ordem e não modela opções, convexidade, liquidação, funding, borrow, liquidez ou slippage. Resultados não são previsão.

## Exemplo de limites

```python
from investai_risk import PortfolioLimits, PortfolioRiskManager

manager = PortfolioRiskManager(PortfolioLimits(
    max_open_positions=5,
    max_concentration_percent=40,
    max_open_risk_percent=2,
))
manager.require_no_violations(engine, pending_opens=1,
                              pending_notional=100,
                              pending_symbol="BTCUSDT",
                              pending_risk=5)
```

Os limites adicionais são avaliados em pré-flight; para uma política de produção, seria necessária uma integração transacional única no motor, testes operacionais e revisão independente.

## Testes

```bash
python -m pytest investai_risk/tests -q
```
