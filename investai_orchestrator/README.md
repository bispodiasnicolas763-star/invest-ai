# INVEST AI ORCHESTRATOR

Orquestrador analitico para DATA → QUANT → BRAIN, com solicitacao opcional de avaliacao consultiva ao RISK por adapters injetados. Executa uma rodada por ativo, valida barras, calcula sinais/backtests, consulta RAG/Advisor e registra eventos por etapa.

## Uso sem RISK

```python
from investai_data import DataService, default_registry
from investai_quant import MovingAverageCross, RsiReversion
from investai_orchestrator import AnalysisOrchestrator

orchestrator = AnalysisOrchestrator(
    DataService(default_registry()),
    [MovingAverageCross(5, 20), RsiReversion(14)],
)
report = orchestrator.run(
    ["BTCUSDT", "ETHUSDT"], source="synthetic",
    timeframe="1h", limit=120,
)
print(report.to_dict())
```

## Com avaliacao consultiva RISK

A composicao da aplicacao (fora do runtime do ORCHESTRATOR) injeta um builder com sizing explicito e um assessor vinculado a conta:

```python
from investai_risk import PortfolioRiskAdvisory, SimulationRiskRequestBuilder

builder = SimulationRiskRequestBuilder(
    simulation_engine,
    lambda asset, strategy, signal, price, timeframe: {
        "pending_notional": configured_notional,
        "pending_risk": configured_risk,
    },
)
assessor = PortfolioRiskAdvisory.from_engine(simulation_engine)

orchestrator = AnalysisOrchestrator(
    data_service,
    strategies,
    risk_request_provider=builder,
    risk_assessor=assessor,
)
```

O sizer precisa ser definido pelo operador; o módulo não estima tamanho por conta própria. `ASSESSED` significa apenas que o snapshot consultado estava dentro da política naquele instante. Um snapshot pode ficar obsoleto logo após a leitura. O `SimulationEngine` reavalia a política na mesma transação da abertura simulada e continua sendo a barreira final.

## Fronteiras

- Falha de um ativo/estratégia não cancela os demais.
- `RiskAssessmentRequest` / `RiskAssessmentResult` são contratos CORE versão 1.0; snapshots de posição são congelados.
- Falhas de provider/assessor, contexto divergente, conta errada, hash divergente ou snapshot vencido resultam em `NOT_ASSESSED`.
- `ASSESSED` não é autorização. O contrato impede `authorization_issued=True` e exige `execution=DISABLED`.
- `financial_orders_sent=False`; o ORCHESTRATOR não cria, abre ou fecha posições.
- O runtime não importa RISK, SIMULATION, broker ou APIs de ordem; a integração ocorre por duck typing/adapters injetados.
- A persistência do cache depende do `DataService` recebido.

```bash
python -m pytest investai_orchestrator/tests -q
```
