# Operacao da observabilidade — 0.8.0

## Objetivo e fronteiras

A camada OBSERVABILITY coleta evidencias sobre a execucao do software, qualidade dos dados, estado de risco e qualidade preditiva. Ela e somente-leitura em relacao a posicoes, caixa, politicas e configuracoes. Nenhum monitor abre/fecha posicoes, altera limites, remove candles, retreina modelos ou promove estrategias.

A API e sincrona. Nao existe daemon, agendador ou loop em background nesta release. A aplicacao que hospeda o INVEST AI deve decidir periodicidade, interrupcao, backoff e ciclo de vida, especialmente no Termux/Android.

## Banco e persistencia

Use um banco dedicado, por exemplo `memory/observability.db`, criado por `Database` e `ObservabilityStore`. Nao aponte o store para `memory/invest.db`, banco do SimulationEngine, banco do RISK ou arquivo legado.

Tabelas:

- `obs_events`: eventos append-only, sequencia crescente e SHA-256 encadeado.
- `obs_metrics`: pontos numericos append-only, indice por nome/tempo.
- `obs_alerts`: estado atual de cada alerta; transicoes OPEN/ACKNOWLEDGED/RESOLVED tambem sao gravadas em `obs_events`.
- `obs_metadata`: versao do schema.

As escritas concorrentes usam `BEGIN IMMEDIATE`. IDs de evento/metrica permitem repeticao idempotente quando o mesmo ID e o mesmo conteudo logico sao reenviados. A reutilizacao de ID com conteudo divergente e rejeitada. Payloads de evento tem limite de 1 MB; labels de metricas tem limite de 4 KB e ate 20 chaves.

## Monitores

### DATA

`DataMonitor.evaluate(bars, timeframe=..., now=..., fetch_stats=...)` verifica candles vazios, tipo/timeframe, ordem, duplicidade, mistura de simbolos, frescor do ultimo candle fechado, rejeicoes do provider e, com amostra suficiente, candidatos a outliers robustos de retorno/volume.

Lacunas intrassessao podem ser habilitadas com `detect_gaps=True`. Mantenha desativado ou configure regras de sessao quando houver feriados, fins de semana ou horarios irregulares. O frescor default aceita ate tres intervalos apos o ultimo fechamento; ajuste ao mercado e timeframe.

### RISK

`RiskMonitor` aceita assessments por estrategia. `BLOCKED` vira WARNING (o bloqueio pode ser o controle funcionando); `NOT_ASSESSED`, hash de politica invalido, snapshot vencido ou declaracao de autorizacao/execucao no canal consultivo viram CRITICAL. Um conjunto vazio e `UNKNOWN`, nao saudavel.

### MODEL

`ModelMonitor.evaluate_predictions` compara primeiro e segundo blocos cronologicos usando MAE e precisao direcional. Forneca previsoes e outcomes OOS, sem misturar dados de treino. `evaluate_feature_drift` calcula PSI com bins obtidos da janela de referencia. `UNKNOWN` e retornado quando a amostra fica abaixo do minimo.

Os thresholds sao controles operacionais configuraveis e nao substituem validacao estatistica, calibracao, PBO, SPA/Reality Check ou revisao independente.

## Alertas e autodiagnostico

`AlertEngine` deduplica por `dedupe_key`, incrementa ocorrencias, permite reconhecimento explicito e resolve alertas do componente quando a condicao desaparece em uma nova avaliacao com evidencia suficiente. Estado `UNKNOWN` nunca resolve alertas anteriores.

`SelfDiagnostic` executa health checks do banco, integridade SQLite, foreign keys, cadeia SHA-256 e tabelas de observabilidade. Checks externos (DATA/QUANT/RISK/servicos) devem ser registrados pelo integrador; os checks built-in nao podem ser sobrescritos.

O autodiagnostico recomenda investigacao; nao tenta reparar automaticamente uma cadeia quebrada. Ao detectar adulteracao, pare escritas, preserve uma copia do banco e investigue fora do arquivo original.

## Integracao com ORCHESTRATOR

Passe `observability=ObservabilityService(store)` no construtor de `AnalysisOrchestrator`. O orquestrador publica seus eventos com `correlation_id=run_id`. Se o backend falhar, a analise prossegue e o relatorio acumula `telemetry_errors`.

## Operacao recomendada

1. Criar e proteger o arquivo do banco de observabilidade separadamente.
2. Definir periodicidade externa adequada aos mercados e recursos do dispositivo.
3. Executar monitores de dados apos cada coleta; risco apos assessments; modelo apos outcomes OOS suficientes.
4. Executar `self_diagnostic()` periodicamente e apos reinicios/restauracoes.
5. Fazer backup consistente do banco e ensaiar restauracao em outro caminho.
6. Exportar/ancorar periodicamente o hash final fora do dispositivo para detectar truncamento/reescrita completa da cadeia.
7. Inspecionar alertas antes de qualquer acao operacional. Nenhum alerta concede autorizacao financeira.

## Limites desta release

Sem notificacoes externas, scheduler nativo, painel web, retenção/expurgo, exportador Prometheus/OpenTelemetry, assinatura HMAC externa ou ancoragem automatica do hash. A compatibilidade Termux/Android ainda requer execucao no aparelho alvo.
