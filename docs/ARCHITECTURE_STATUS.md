# Estado da arquitetura — 25/12/2026 | release local 0.8.0

## Base avaliada

A release 0.8.0 é uma cópia de trabalho derivada da base 0.7.0. As versões 0.7.0, 0.6.0 e 0.5.0 foram preservadas separadamente. Nenhuma alteração foi enviada ou mesclada no GitHub; `main` permanece intacto. A validação desta release ocorre em Linux x86_64, não em Termux/Android.

A suíte final registrou 827 testes, 1.115 subtestes e 90,4% de cobertura combinada nos sete pacotes modulares; `compileall`, aplicação do patch, verificação de hashes e extração limpa do ZIP passaram. Tanto a cópia atualizada pelo patch quanto o ZIP extraído repetiram os 827 testes e 1.115 subtestes. O ambiente detectado foi Linux x86_64, sem `PREFIX`: a validação nativa no Termux/Android permanece pendente.


## Entrega 0.8.0 — Observability

- Novo pacote `investai_observability`, dependente apenas de `investai_core`; nenhum pacote financeiro depende dele.
- `ObservabilityStore` usa banco dedicado, schema version 1, eventos append-only com SHA-256 encadeado, métricas append-only, IDs idempotentes, transações `BEGIN IMMEDIATE` e alert state persistido.
- `DataMonitor` avalia frescor, ordenação, timeframe, símbolos misturados, gaps opcionais, rejeição, timestamps futuros e outliers candidatos de preço/volume.
- `RiskMonitor` sinaliza bloqueios, não-avaliações, hashes ausentes/inválidos, snapshots vencidos e qualquer declaração de autorização/execução na camada consultiva.
- `ModelMonitor` compara MAE/acurácia entre janelas e calcula PSI de features; amostras insuficientes retornam `UNKNOWN`.
- `AlertEngine` deduplica, reconhece, resolve e audita transições. Um estado `UNKNOWN` nunca resolve alertas antigos.
- `SelfDiagnostic` verifica banco, foreign keys, cadeia de eventos e checks registrados; não tenta reparar corrupção automaticamente.
- `MonitoringRuntime` é síncrono; não inicia scheduler, threads ou daemon. Notificações externas e dashboard não fazem parte desta release.
- `AnalysisOrchestrator` aceita adapter opcional de telemetria; erros são apresentados em `telemetry_errors` e não invalidam a análise.

## Limites da observabilidade

- Hash-chain e triggers são tamper-evident e protegem contra alteração acidental, mas não substituem assinatura ou ancoragem externa.
- Sem retenção automática, exporter Prometheus/OpenTelemetry, notificações, dashboard, scheduler ou validação Android.
- PSI/MAE são indicadores para investigação e exigem janelas OOS/comparáveis; não comprovam drift causal ou qualidade preditiva.

## Camadas e capacidade

| Área | Capacidade presente | Fronteira / lacuna ainda aberta |
|---|---|---|
| CORE | Configuração SIMULATION-only, contratos compartilhados, incluindo `RiskAssessmentRequest`/`RiskAssessmentResult` versão 1.0, SQLite, WAL, migrations com checksum, backup/restauração, logs, relógio e health registry | Teste nativo Android, retenção externa, restauração operacional periódica |
| DATA | REST público, CSV local, fonte sintética explicitamente marcada, OHLCV rigoroso, gap/dedup/qualidade, cache e ingestão incremental com checkpoint/retry | Sem WebSocket, cursor histórico universal, rate-limit distribuído, calendários, corporate actions ou reconciliação multi-provider |
| QUANT | Indicadores, estratégias built-in, backtest LONG/SHORT simplificado e multiativo, custos, métricas, walk-forward com purge/embargo, nested Strategy Lab, circular bootstrap e Holm | Estatística comparativa exploratória; sem SPA/Reality Check, PBO, microestrutura, funding/borrow, rebalanceamento por pesos-alvo ou validação independente cross-market |
| RISK | Risk Gate legado HMAC, limites multidimensionais por ativo/classe/setor/moeda/fator, snapshot evaluator, advisory vinculado à conta/hash/frescor e política persistida por conta | Política multidimensional é opcional; mudança exige migração explícita ainda manual; falta stress de liquidez/contraparte |
| BRAIN | KB com hash/procedência, trust tier editorial, validade temporal e lifecycle, TF-IDF, RAG citável, evidence ledger, aprendizado, memória, registry e advisor | Trust tier não é verificado automaticamente; sem LLM/embeddings; não autoriza nem decide execução |
| ORCHESTRATOR | Pipeline DATA→QUANT→BRAIN e consulta tipada/versionada ao RISK por adapters injetados; valida ativo/estratégia/sinal/preço/conta/hash; isolamento de falhas e relatório serializável | Não autoriza operações; falha fechada em `NOT_ASSESSED`; não substitui o Risk Gate transacional nem abre posições |
| SIMULATION | Risk Gate HMAC obrigatório; enforcement opcional dos limites multidimensionais na transação de abertura; política/hash por conta; auditoria de estado | Sem execução real; auditoria é somente-leitura; necessita validação nativa Android e ensaios operacionais prolongados |
| `investai_observability/` | Eventos/métricas append-only, alertas, DATA/RISK/MODEL monitors e SelfDiagnostic | Síncrono; sem scheduler, notificações, dashboard, retenção ou ancoragem externa |
| LEGADO | `core/`, `simulation/`, `markets/` preservados; regressão e testes de crash em abertura/fechamento | Ainda requer validação Termux e expansão de testes adversariais/concor­rentes |

## Entregas 0.7.0

- CORE: contrato `RiskAssessmentRequest` / `RiskAssessmentResult` versão 1.0, validação de payload, serialização e congelamento recursivo de snapshots.
- SIMULATION: `get_portfolio_risk_snapshot()` lê conta, caixa, posições e política em uma transação SQLite somente-leitura. O equity apresentado é cash + notional de entrada aberto; não inclui marcação a mercado/PnL não realizado.
- RISK: assessor vincula política e hash ao `account_id`, confere SHA-256 e frescor e retorna apenas `ASSESSED`, `BLOCKED` ou `NOT_ASSESSED`. O builder exige sizing explícito.
- ORCHESTRATOR: adapters injetados, validação de ativo/estratégia/ação/timeframe/força/preço, request ID/conta/hash e degradação de falhas para `NOT_ASSESSED`. O runtime não importa RISK/SIMULATION/legado diretamente.
- Correção da leitura de snapshots congelados: exposição passa a aceitar `Mapping` e não apenas `dict`.

## Segurança e limites

- Modo permanece SIMULATION/advisory-only; nenhuma credencial de corretora ou ordem real.
- O ORCHESTRATOR pode solicitar avaliação consultiva via contrato CORE e adapter RISK, mas não chama o Risk Gate de autorização, não autoriza e não abre posição. A barreira transacional final está no `SimulationEngine`.
- A política multidimensional deve ser explicitamente configurada por conta. Uma alteração posterior exige procedimento de migração; não há comando de migração automática.
- Metadados de confiança documental são declarações editoriais, não prova de autoridade.
- Circular block bootstrap + Holm e nested walk-forward são controles de pesquisa; não substituem SPA/Reality Check, PBO, independência entre mercados/regimes ou revisão estatística externa.
- Provider sintético não equivale a cotação real; Linux não prova compatibilidade runtime com Termux/Android.

Consulte `TEST_RESULTS.txt`, `RELATORIO_ETAPA_0_7.md` e `docs/ROADMAP.md` para evidências e lacunas.
