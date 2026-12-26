# investai_observability

Camada independente de telemetria, monitores, alertas persistentes e autodiagnostico.

## Componentes

- `ObservabilityStore`: SQLite isolado para eventos encadeados SHA-256, metricas append-only e estado atual dos alertas.
- `DataMonitor`: frescor, sequencia/timeframe, lacunas opcionais, taxa de rejeicao e outliers robustos candidatos de preco/volume.
- `RiskMonitor`: `ASSESSED`, `BLOCKED`, `NOT_ASSESSED`, hash de politica, idade do snapshot e violacao da fronteira consultiva.
- `ModelMonitor`: degradacao de MAE/acuracia direcional e drift de features por Population Stability Index (PSI).
- `AlertEngine`: deduplicacao, refresh, reconhecimento, resolucao e preservacao de alertas durante estados `UNKNOWN`.
- `SelfDiagnostic`: health checks registrados, integridade SQLite e verificacao da cadeia de eventos.
- `MonitoringRuntime`: fachada sincrona para executar e persistir os resultados.

## Uso

```python
from investai_core import Database
from investai_observability import (
    MonitoringRuntime, ObservabilityService, ObservabilityStore,
)

store = ObservabilityStore(Database("memory/observability.db"))
service = ObservabilityService(store)
runtime = MonitoringRuntime(service)

result = runtime.evaluate_data(
    bars, timeframe="1h", fetch_stats={"received": 100, "rejected": 2}
)
print(result["result"].to_dict())
print(runtime.self_diagnostic().to_dict())
```

Para risco, passe a lista de assessments consultivos retornados pelo contrato RISK. Para qualidade de modelo, passe previsoes e resultados realizados cronologicamente e, preferencialmente, fora da amostra. `evaluate_feature_drift` exige janelas de referencia e corrente.

## Limites operacionais

- O pacote nao cria threads, timers, schedulers, workers nem processos em background. O chamador decide quando executar o ciclo.
- Alertas ficam persistidos no banco; esta versao nao envia notificacoes push/e-mail/webhook.
- Um `UNKNOWN` nao resolve alertas ativos. Resolucao requer uma avaliacao posterior com evidencia suficiente.
- A deteccao de lacunas e opcional, pois mercados com sessoes/feriados exigem calendarios. O limite padrao de frescor pode precisar ser configurado para o mercado/timeframe.
- Outliers de preco/volume sao avisos para investigacao; nao removem candles nem provam erro do provider.
- PSI e comparacao de MAE/acuracia sao sinais estatisticos, nao testes formais de significancia ou prova de drift causal. O chamador deve usar previsoes OOS e janelas temporais comparaveis.
- Hash-chain e triggers SQLite tornam adulteracoes detectaveis e dificultam alteracoes acidentais; nao protegem contra um atacante com controle total do arquivo capaz de reescrever toda a cadeia. Para maior garantia, ancore periodicamente o hash final em armazenamento externo confiavel e proteja o dispositivo/banco.
- Eventos e metricas sao append-only na API/SQLite. Nao existe retencao/expurgo automatico nesta fase.
- O banco de observabilidade deve ser separado dos bancos de simulacao e do legado.

`AnalysisOrchestrator` aceita um adapter injetado com `record_event()`. Falhas de telemetria sao informadas em `OrchestrationReport.telemetry_errors` e nao interrompem o pipeline analitico; isso nao significa que telemetria foi persistida quando o backend falhou.
