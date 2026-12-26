# INVEST AI RISK — risco, exposição e stress testing

Camada de risco e pré-flight. O Risk Gate HMAC legado continua obrigatório para toda abertura simulada. Opcionalmente, `SimulationEngine` aplica limites multidimensionais de carteira na mesma transação SQLite da abertura; o pacote não habilita negociação real.

## Capacidades

| Módulo | Responsabilidade |
|---|---|
| `authorization.py` | Fachada que delega autorização HMAC ao Risk Manager legado e verifica parâmetros de risco |
| `exposure.py` | Exposição, concentração, posições sem stop e risco agregado somente leitura |
| `portfolio.py` | Avaliação de snapshot e pré-flight com posições, notional e risco pendentes; concentração por símbolo, classe, setor, moeda e fator |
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

Para enforcement durante a abertura simulada, configure a política diretamente no `SimulationEngine`. O snapshot de posições abertas e a posição pendente são avaliados dentro do mesmo `BEGIN IMMEDIATE` que grava nonce, caixa, posição e evento. A avaliação usa a mesma conexão/transação do motor; não abre uma segunda conexão.

```python
from simulation.engine import SimulationEngine
from investai_risk import PortfolioLimits

engine = SimulationEngine(
    database_path="memory/invest.db",
    account_name="research",
    portfolio_limits=PortfolioLimits(
        max_open_positions=5,
        max_concentration_percent=40,
        max_by_asset_class_percent={"CRYPTO": 50},
        max_by_sector_percent={"TECH": 35},
        max_by_currency_percent={"USD": 70},
        max_by_factor_percent={"MARKET": 60},
    ),
    portfolio_metadata_by_symbol={
        "BTCUSDT": {
            "asset_class": "CRYPTO", "sector": "DIGITAL_ASSETS",
            "currency": "USD", "factors": {"MARKET": 1.0},
        },
    },
)
```

A política e os metadados são persistidos por conta com hash de integridade e restaurados no reinício. Uma configuração divergente é recusada até migração explícita; não existe migrador automático nesta versão. A política multidimensional é opcional para preservar contas legadas, que continuam protegidas pelo Risk Gate HMAC e limites legados. Quando uma dimensão é configurada, metadados ausentes ou limite inexistente para grupo observado falham fechados. `engine.audit_state()` verifica integridade SQLite, foreign keys, reconciliação de caixa, reservas, eventos e uso de autorizações; é somente-leitura e não corrige divergências.

## Testes

```bash
python -m pytest investai_risk/tests -q
```

## Concentracao por classe, setor, moeda e fator

`PortfolioLimits` aceita limites opcionais por grupo. Os percentuais de
classe/setor/moeda sao calculados sobre o notional bruto total; fator usa
`notional * abs(beta)` dividido pelo notional bruto total. Os metadados devem
ser fornecidos explicitamente por simbolo — o pacote nao inventa setor, moeda
ou beta e bloqueia o pre-flight quando um metadado exigido estiver ausente.

```python
limits = PortfolioLimits(
    max_concentration_percent=40,
    max_by_asset_class_percent={"CRYPTO": 50, "ETF": 80},
    max_by_sector_percent={"TECH": 35},
    max_by_currency_percent={"USD": 70},
    max_by_factor_percent={"MARKET": 60},
)
manager = PortfolioRiskManager(limits)
report = manager.check(engine, metadata_by_symbol={
    "BTCUSDT": {
        "asset_class": "CRYPTO", "sector": "DIGITAL_ASSETS",
        "currency": "USD", "factors": {"MARKET": 1.0},
    },
})
```

`PortfolioRiskManager.check()` continua disponível para consultas read-only/pre-flight. O motor utiliza `check_snapshot()` dentro da transação de abertura quando há política configurada. Os metadados nesta release são declarados pelo operador e persistidos com a política; não há serviço externo de classificação, atualização automática nem migração automatizada de política.
