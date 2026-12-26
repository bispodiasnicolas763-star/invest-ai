# INVEST AI

Plataforma modular de pesquisa de mercado, engenharia de dados, análise quantitativa, gestão de risco e apoio consultivo. O estado entregue é **SIMULATION / advisory-only**: a aplicação não envia ordens a corretoras e não habilita negociação financeira real.

> **Aviso operacional:** backtests, dados históricos, regras e estimativas de risco não garantem resultados futuros. Resultados dependem da qualidade dos dados, das premissas de custos e do modelo de execução.

## Observabilidade e autodiagnostico — 0.8.1

A manutencao 0.8.1 corrige a publicacao de snapshots SQLite em plataformas Android/Termux sem `os.link()`, mantendo a reserva exclusiva do destino e a politica de nao sobrescrita. A camada HTTP tambem fecha as respostas `HTTPError` para evitar vazamento de descritores.

O pacote `investai_observability` adiciona trilha de eventos SHA-256, metricas persistentes append-only, alertas OPEN/ACKNOWLEDGED/RESOLVED, monitores de DATA/RISK/MODEL, drift PSI, degradacao de previsoes e `SelfDiagnostic`. O `AnalysisOrchestrator` pode publicar eventos em um adapter opcional; falhas do backend sao reportadas sem interromper o pipeline analitico. Consulte `investai_observability/README.md` e `docs/OBSERVABILITY_OPERATIONS.md`.

A camada e sincrona: nao cria daemon, scheduler ou threads. Alertas sao persistidos localmente, sem notificacoes externas nesta versao. A cadeia de hash e tamper-evident, nao uma ancora externa inviolavel. O banco deve ser separado dos bancos financeiros/simulados.

## Backtest multiativo

O QUANT inclui `PortfolioBacktester`, experimental, com caixa compartilhado,
limites por posição e exposição bruta, LONG/SHORT com colateral 1:1 e custos
uniformes. Não modela FX, calendário de bolsas, funding/borrow, liquidação ou
impacto de mercado. Em calendários assíncronos, métricas anualizadas podem
ser enviesadas. Consulte `investai_quant/README.md`.

## Ingestao incremental de mercado

A camada DATA agora inclui `IncrementalIngestor`, com checkpoint persistente
por fonte/simbolo/timeframe, retry limitado para falhas transientes, intervalo
minimo entre requisicoes e commit atomico de candles + checkpoint. Como os
providers atuais nao oferecem cursor universal, a coleta reprocessa uma janela
sobreposta e depende do UPSERT para idempotencia. Consulte
`investai_data/README.md`.

## Orquestracao analitica

O pacote `investai_orchestrator` coordena uma rodada DATA → QUANT → BRAIN,
com isolamento de falhas por ativo, validacao de barras, sinais, backtests,
RAG/Advisor opcionais e eventos estruturados. Desde 0.7.0 pode solicitar
avaliacao consultiva do RISK via contrato tipado/versionado 1.0, com snapshot
imutavel, hash de politica, vinculo ao account_id e limite de frescor. Falhas
permanecem `NOT_ASSESSED`; `ASSESSED` nunca significa autorizacao. O
`SimulationEngine` continua sendo a barreira transacional final.

## Conhecimento com procedencia

A KnowledgeBase registra SHA-256 do conteudo, tipo de fonte, datas de
publicacao/validade, tags e nivel editorial de confianca. Documentos podem
ser superseded/retracted; a busca padrao exclui documentos fora da validade
ou que nao estejam CURRENT. As citacoes do RAG preservam o hash e os
metadados. O `trust_tier` e declarado pelo catalogador, nao verificado
automaticamente.

## Strategy Lab

`investai_quant.StrategyLab` registra candidatos allowlisted, gera grades
parametricas limitadas e persiste experimentos com hashes de dataset e
protocolo. A versao 0.6.0 adiciona walk-forward com purge/embargo configuraveis,
selecao nested (candidatos escolhidos apenas no treino interno e avaliados no
teste externo intocado), circular block bootstrap e correcao de Holm para
comparacoes multiplas. Os resultados permanecem exploratorios, sensiveis ao
tamanho da amostra/bloco e nao promovem estrategias automaticamente.

## Mapa da arquitetura

| Camada | Responsabilidade | Estado nesta entrega |
|---|---|---|
| `investai_core/` | Contratos, incluindo pedidos/resultados de risco versão 1.0, configuração, SQLite, migrações, logs, relógio e health registry básico | Implementada; testes locais |
| `investai_data/` | Providers públicos, CSV histórico, normalização OHLCV, qualidade, cache e ingestão incremental | Implementada; rede depende de disponibilidade externa |
| `investai_quant/` | Indicadores, estratégias, backtest LONG/SHORT e multiativo, walk-forward com purge/embargo, Strategy Lab nested e comparações com Holm | Implementada para pesquisa; inferência estatística exploratória, sem promoção automática |
| `investai_risk/` | Fachada do Risk Gate legado, pré-flight multidimensional, advisory vinculado à conta/hash/frescor, snapshots, exposição, sizing, auditoria e stress testing | Advisory consultivo; limites de carteira configurados continuam aplicados transacionalmente pelo SimulationEngine; gate legado continua obrigatório |
| `investai_brain/` | Knowledge base governada, proveniência/validade, RAG com citações, evidências, memória, aprendizagem e advisor | Implementada como inteligência determinística consultiva; sem LLM integrado |
| `investai_orchestrator/` | Coordenação analítica DATA → QUANT → BRAIN e solicitação consultiva RISK por adapters injetados, isolamento de falhas e eventos | Implementado; não autoriza, não executa Risk Gate nem emite ordens |
| `investai_observability/` | Trilha de eventos, métricas, alertas persistentes, monitores DATA/RISK/MODEL e autodiagnóstico | Implementada; execução sincrona e sem notificacoes externas |
| `core/`, `simulation/`, `markets/` | Núcleo legado, motor de simulação e integrações existentes | Preservados e incluídos na suíte de regressão |

## Princípios de segurança

1. A execução financeira real permanece desativada. A configuração recusa modo diferente de `SIMULATION`.
2. O BRAIN produz sugestões, não ordens. O guardrail AST e a matriz de dependências isolam essa camada do motor e do Risk Gate.
3. Aberturas simuladas passam pelo Risk Gate HMAC do núcleo legado, com revalidação transacional e nonce de uso único. Quando uma política multidimensional é configurada para a conta, o snapshot de posições e o ativo pendente são avaliados dentro da mesma transação `BEGIN IMMEDIATE` que grava a abertura.
4. Políticas multidimensionais são persistidas por conta com hash de integridade; reinícios as restauram e divergências são recusadas até migração explícita. A política é opcional para preservar contas legadas; grupos observados sem limite/metadado requerido falham fechados.
5. Limites de risco não são alterados por variáveis de ambiente nem por sugestões do BRAIN.
6. A camada de dados não inventa candles: registros inválidos são rejeitados com motivo.
7. Nenhuma credencial de corretora é necessária ou incluída nesta entrega.

## Requisitos

- Python 3.11 ou superior.
- Runtime: biblioteca padrão do Python; providers HTTP usam `urllib`.
- Desenvolvimento/testes: `pytest` e `pytest-cov`.

### Ambiente desktop

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

### Termux / Android

```bash
pkg update
pkg install python
cd ~/invest-ai
python -m pip install -r requirements-dev.txt
bash scripts/termux_validate.sh
```

O script realiza compilação e suíte completa. Para cobertura:

```bash
bash scripts/run_quality.sh --coverage
```

## Backup e restauração SQLite

Os bancos geridos por `investai_core.Database` podem gerar snapshots consistentes via API nativa do SQLite. O destino não é sobrescrito sem `overwrite=True`; backup e restauração validam `integrity_check` e `foreign_key_check` antes de publicar o arquivo.

```python
from investai_core import Database

source = Database("memory/market.db")
source.backup_to("backups/market.snapshot.db")

# Para restaurar, prefira um caminho de destino separado até validar:
restored = Database("memory/market.restore-test.db")
restored.restore_from("backups/market.snapshot.db")
```

Teste a restauração em caminho separado antes de substituir o banco ativo. Isso não substitui cópia de diretórios/configuração nem retenção externa.

## Dados históricos CSV

`CsvHistorySource` permite importar CSV local sem rede. Cada origem deve ser registrada explicitamente com a classe do ativo. Colunas `symbol` e `timeframe` no CSV são opcionais:

```python
from investai_core import Database, AssetClass
from investai_data import CandleStore, CsvHistorySource, DataService, ProviderRegistry

registry = ProviderRegistry()
registry.register(CsvHistorySource(
    "dados/ativo.csv",
    asset_class=AssetClass.EQUITY,
))
service = DataService(registry, CandleStore(Database("memory/market.db")))
result = service.fetch("csv_history", "PETR4", "1d", limit=500)
```

A estrutura exata das colunas está documentada em `investai_data/README.md`.

## Backtest e limites do modelo

O backtester suporta posições LONG e SHORT com colateral 1:1, execução conservadora de stops por gap e custos parametrizados. Isso **não** representa futuros, margem alavancada, empréstimo de ativos, funding, borrow fees, liquidação, fila de ordens, profundidade de livro ou latência. O modelo deve ser tratado como laboratório de estratégia, não como simulador de corretora.

O walk-forward mantém janelas OOS cronológicas e não sobrepostas; purge/embargo podem abrir lacunas deliberadas para reduzir contaminação entre treino e teste. O nested walk-forward separa seleção interna e teste externo, e comparações aplicam bootstrap circular e Holm. Esses métodos reduzem fontes específicas de viés, mas não equivalem a SPA/Reality Check ou Probability of Backtest Overfitting, nem substituem validação em outros mercados/regimes e revisão independente.

## Limitações conhecidas e trabalho futuro

- A observabilidade 0.8.0 nao possui scheduler nativo, notificacoes externas, dashboard, exporter Prometheus/OpenTelemetry, retencao automatica ou ancoragem externa da cadeia. A compatibilidade Termux/Android ainda precisa ser executada no dispositivo.

- Sem integração LLM (local ou nuvem); o BRAIN usa regras determinísticas e RAG extrativo com citações.
- O ORCHESTRATOR solicita avaliação consultiva via contrato CORE/RISK 1.0, mas não tem autoridade de autorização. `ASSESSED` significa apenas que a fotografia estava dentro da política consultada; a avaliação final e atômica ocorre novamente no SimulationEngine na abertura. Snapshots podem ficar obsoletos imediatamente e o sizer deve ser configurado explicitamente.
- O Strategy Lab possui nested walk-forward, purge/embargo e ajuste Holm exploratório; ainda faltam SPA/Reality Check, Probability of Backtest Overfitting, testes cross-market independentes e análise robusta de data snooping.
- A política multidimensional do RISK é opcional por conta; não há ferramenta automatizada de migração de política. A alteração exige procedimento operacional explícito.
- Sem execução por corretora, paper trading conectado ou gestão de ordens reais.
- Sem derivativos completos: funding, margem, liquidação, contratos, opções e futuros não são modelados.
- Providers REST dependem de rede, disponibilidade e mudanças de API; ainda exigem testes contratuais periódicos contra os serviços externos.
- Stress testing implementado é linear de primeira ordem; ainda faltam cenários com volatilidade/correlação dinâmicas, fatores, liquidez, funding e convexidade.
- Sem otimização de carteira robusta multiobjetivo, atribuição de risco por fator ou otimização com restrições realistas.
- A auditoria `SimulationEngine.audit_state()` detecta divergências, mas é somente-leitura: não corrige dados automaticamente nem substitui reconciliação operacional independente.
- Validação nativa no Termux/Android ainda precisa ser executada no dispositivo de destino.

Consulte `docs/ARCHITECTURE_STATUS.md`, `docs/ROADMAP.md` e `docs/TERMUX_VALIDATION.md` para o estado e os próximos marcos.
