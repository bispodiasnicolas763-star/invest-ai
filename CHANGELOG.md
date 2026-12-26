# Changelog

## 0.8.1 — compatibilidade de backup SQLite em Android/Termux (26/12/2026)

- Corrigida a publicacao de backups sem dependencia de `os.link`, ausente no Python 3.14.11 observado no Termux/Android usado na primeira validacao.
- O caminho sem sobrescrita reserva o destino com `O_CREAT | O_EXCL`; a reserva fica sem permissao de leitura e e substituida por `os.replace` somente depois que o snapshot temporario foi fechado e validado com `PRAGMA integrity_check` e `foreign_key_check`.
- A limpeza de falhas compara identidade de dispositivo/inode e remove apenas a reserva criada pela propria chamada; um arquivo concorrente que substitua a reserva e preservado.
- Sobrescrita continua exigindo `overwrite=True` e usa substituicao atomica.
- Testes adicionais cobrem ausencia de `os.link`, corrida de criacao concorrente, falha durante publicacao e preservacao de destino concorrente.
- Respostas `HTTPError` agora fecham o objeto de resposta subjacente antes de converter o erro em `ProviderError`, evitando vazamento de descritor/`ResourceWarning` em respostas 429/503.
- Validacao Linux repetida: **832 testes e 1.115 subtestes aprovados**, compilacao aprovada, sem `ResourceWarning` na execucao de cobertura; cobertura modular de 90,4%.

Limite: a validacao acima foi reproduzida em Linux x86_64/Python 3.13.5. A correcao foi motivada por evidencia do Android/Termux (Python 3.14.11/SQLite 3.55.0), mas a 0.8.1 ainda precisa ser executada novamente no aparelho para confirmar o comportamento nativo.

## 0.8.0 — observabilidade e autodiagnostico (25/12/2026)

- Novo pacote `investai_observability` com banco SQLite dedicado para eventos SHA-256 encadeados, metricas append-only e estado persistente de alertas.
- Triggers SQLite impedem UPDATE/DELETE acidentais na trilha de eventos e metricas; verificacao detecta alteracoes, sequencias e encadeamentos invalidos.
- Alertas OPEN/ACKNOWLEDGED/RESOLVED com deduplicacao, ocorrencias, transicoes auditadas e preservacao de alertas quando a avaliacao retorna UNKNOWN.
- Monitores DATA para frescor, sequencia OHLCV, gaps opcionais, rejeicao de dados, timestamp futuro e potenciais outliers; RISK para NOT_ASSESSED, bloqueios, hash/frescor e fronteira de autoridade; MODEL para MAE, acuracia direcional e PSI.
- `SelfDiagnostic` valida SQLite, foreign keys e cadeia de auditoria, com health checks extensíveis sem permitir shadowing dos checks criticos.
- `MonitoringRuntime` coordena ciclos sincronos; nao cria processos, threads ou schedulers em background.
- ORCHESTRATOR aceita adapter opcional `record_event`; falha de telemetria nao interrompe analise e fica registrada em `telemetry_errors`.
- Atualizados matriz de dependencias, CI, scripts de qualidade, roadmap, README e manual operacional.

Limites: sem notificacoes push/e-mail/webhook, dashboard, scheduler nativo, exporters, retencao automatica ou ancoragem externa da hash-chain. PSI/MAE sao indicadores operacionais, nao certificacao estatistica. A validacao nativa Termux/Android continua pendente.

## 0.7.0 — contrato consultivo ORCHESTRATOR ↔ RISK (25/12/2026)

- `investai_core.risk_contracts` define contrato tipado/versionado `1.0` para pedidos e resultados consultivos de risco; snapshots e posicoes sao congelados para evitar mutacao entre camadas.
- `SimulationEngine.get_portfolio_risk_snapshot()` fornece leitura consistente de conta, caixa, posicoes abertas e politica hasheada em uma transacao SQLite somente-leitura. Snapshot e informativo e pode ficar obsoleto; a abertura continua revalidando tudo no `BEGIN IMMEDIATE` final.
- `PortfolioRiskAdvisory` vincula a politica ao `account_id`, recalcula SHA-256, verifica a idade do snapshot e retorna `ASSESSED`, `BLOCKED` ou `NOT_ASSESSED`. Nao emite autorizacao, nao consome nonce e nao abre posicoes.
- `SimulationRiskRequestBuilder` exige sizing explicito e nao inventa notional/risco; recusa snapshots incompatíveis ou fora do modo `DISABLED`.
- ORCHESTRATOR recebe provider/assessor por injecao, valida contexto (conta, ativo, estrategia, timeframe, sinal, preco, request ID e hash), regista resultado por estrategia e degrada falhas para `NOT_ASSESSED`.
- A matriz de dependencias garante que o runtime do ORCHESTRATOR depende apenas dos contratos compartilhados do CORE; nao importa diretamente RISK, SIMULATION ou adaptadores legados.
- Ajuste no calculador de exposicao para aceitar `Mapping` imutavel, permitindo avaliar snapshots congelados sem enfraquecer a protecao contra mutacao.

Limites: a avaliacao do ORCHESTRATOR e consultiva e nao pode autorizar ou substituir o enforcement transacional do `SimulationEngine`. O sizer precisa ser fornecido explicitamente e calibrado pelo operador; resultados podem ficar desatualizados imediatamente apos a leitura. Sem validacao nativa Termux/Android nesta sessao.
## 0.6.0 — risco transacional e validacao quantitativa (25/12/2026)

- `SimulationEngine` agora pode aplicar `PortfolioLimits` dentro da mesma transacao `BEGIN IMMEDIATE` da abertura simulada, usando snapshot lido na conexao que grava nonce, caixa, posicao e evento.
- Politicas de portfolio e metadados por ativo ficam persistidos e hasheados por conta; reinicio restaura a politica. Alteracao divergente e bloqueada ate migracao explicita. Ausencia de metadados/limites dimensionais exigidos falha fechado.
- Novo `audit_state()` somente-leitura reconcilia caixa, exposicao reservada, eventos OPEN/CLOSE, uso de autorizacoes, integridade SQLite e foreign keys.
- Testes subprocess de crash durante fechamento simulados apos atualizacao do caixa e apos alteracao do estado da posicao confirmam rollback integral e reconstrucao valida.
- `WFConfig` adiciona `purge_bars` e `embargo_bars`, incluidos nos hashes do protocolo e nos relatorios.
- `StrategyLab.evaluate_nested()` faz selecao de candidatos somente no treino interno e pontua o escolhido no teste externo intocado; relatorios persistidos, candidatos continuam `RESEARCH_ONLY`.
- `StrategyLab.compare_experiments()` aplica circular block bootstrap aos retornos OOS e correcao Holm para comparacoes multiplas, exigindo mesma coorte dataset/protocolo/simbolo/timeframe e destacando amostras insuficientes.
- Novos testes de integracao, validacao estatistica, persistencia/imutabilidade de politica e auditoria de reconciliacao.

Limites: a politica de portfolio e opcional e precisa ser configurada por conta; a migracao/alteracao de politica exige procedimento explicito. A comparacao estatistica e exploratoria, sensivel a janela e tamanho do bloco, e nao substitui SPA/Reality Check, validacao em outros regimes/mercados ou revisao independente. O ORCHESTRATOR continua sem autoridade para autorizar operacoes e declara `NOT_ASSESSED`. Sem validacao nativa em Termux/Android nesta sessao.
## 0.5.0 — orquestracao, conhecimento governado e Strategy Lab (25/12/2026)

- Novo `investai_orchestrator`: pipeline analitico DATA → QUANT → BRAIN, isolamento de falhas por ativo, eventos rastreaveis, validacao de barras e relatorios serializaveis.
- O orquestrador declara explicitamente `RISK_PRECHECK=NOT_RUN`, `risk_status=NOT_ASSESSED` e `execution=DISABLED`; nao importa motor de simulacao, broker ou APIs de abertura.
- KnowledgeBase ganhou SHA-256 por documento, deduplicacao opcional serializada, metadados de procedencia, trust tier declarado, datas de publicacao/validade e ciclo de vida CURRENT/SUPERSEDED/RETRACTED.
- Busca e RAG ignoram por padrao documentos expirados, futuros, superseded ou retracted; citacoes carregam hash e proveniencia. Bancos legados recebem backfill idempotente.
- Novo `investai_quant.StrategyLab`: registro allowlisted de candidatos, grade parametrica limitada, walk-forward, hashes de dataset/configuracao, experimentos SQLite, comparacao apenas em dataset identico e gates heurísticos explicitos.
- Nenhum candidato e promovido automaticamente; candidatos permanecem `RESEARCH_ONLY`, com resultados `INSUFFICIENT_EVIDENCE`, `REJECTED_BY_HEURISTIC` ou `REVIEW_REQUIRED`.
- Deduplicacao e registros concorrentes do Strategy Lab usam `BEGIN IMMEDIATE` para proteger operacoes idempotentes.
- Testes de integracao DATA/QUANT/BRAIN, falhas isoladas, contratos invalidos, concorrencia, governanca da KB, validacao temporal, anti-leakage e nao-promocao.

Limites: o orquestrador ainda nao chama o Risk Gate nem integra os novos limites multidimensionais dentro de uma transacao de abertura; apenas explicita que risco nao foi avaliado. O Strategy Lab usa bibliotecas de estrategia allowlisted e walk-forward existente; nao executa nested/purged cross-validation nem controla por si so o vies de multiplos testes. `REVIEW_REQUIRED` e somente uma classificacao heuristica de pesquisa, nunca autorizacao de operacao.
## 0.4.0 — limites multidimensionais de carteira (25/12/2026)

- Risk PortfolioLimits agora aceita tetos por classe de ativo, setor, moeda e fator.
- Metadados sao explicitos por simbolo; ausencia de dados exigidos ou limite nao configurado para grupo observado bloqueia o pre-flight, sem inferencias silenciosas.
- Exposicao de classe/setor/moeda e medida como percentual do notional bruto; fator usa notional ponderado por beta absoluto.
- Limites sao normalizados e imutaveis; limites pendentes entram no calculo.
- Testes para agregacao multi-simbolo, fatores long/short, metadados ausentes/malformados e enforcement via `require_no_violations`.
- Testes de encerramento abrupto do processo durante migracao, ingestao e abertura simulada.
- Fuzz deterministico de 750 linhas OHLCV adversariais.

Limite: permanece um pre-flight read-only. O SimulationEngine nao invoca automaticamente estes limites; enforce atomico requer metadados versionados dentro da transacao de abertura.
## 0.3.0 — ingestao incremental e backtest multiativo (25/12/2026)

- Ingestao incremental por fonte/simbolo/timeframe com checkpoint SQLite.
- Persistencia de candles e checkpoint na mesma transacao `BEGIN IMMEDIATE`.
- Retry exponencial limitado com jitter para falhas transientes; erros permanentes nao sao repetidos.
- Rate-limit minimo por instancia, thread-safe e configuravel.
- UPSERT idempotente para janela sobreposta; checkpoint monotonicamente crescente.
- Backtest multiativo experimental com caixa compartilhado, LONG/SHORT 1:1, stops, limite por posicao, teto de exposicao bruta e maximo de posicoes.

Limites: sem cursor universal de historico, WebSocket, rate-limit distribuido, calendario de sessoes, custos por classe/venue, FX, borrow/funding ou liquidacao. Sem execucao financeira real.
## 0.2.0 — continuidade tecnica (25/12/2026)

- Endurecimento de validacao numerica dos indicadores, metricas e camada consultiva.
- Backtest LONG/SHORT simplificado e sizing direcional, com limites explicitados.
- Melhorias em auditoria concorrente, preflight de risco agregado e migracoes SQLite serializadas.
- CSV historico com classe de ativo/flag adjusted e persistencia dessas propriedades.
- Stress testing de carteira LONG/SHORT e block bootstrap historico reprodutivel.
- Scripts padronizados de qualidade, configuracao pytest/coverage e workflow CI 3.11–3.14.

Esta versao nao habilita negociacao real nem declara validacao no Termux.
