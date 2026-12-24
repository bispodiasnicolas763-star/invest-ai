# Contratos planejados da API

**Nenhum destes endpoints existe hoje.** Este documento descreve o que a interface espera quando o núcleo Python ganhar uma API HTTP. A lista oficial está em `config/endpoints.js`. O formato exato de cada campo está em `adapters/ui-adapter.js`, que recusa respostas fora do contrato.

Os campos de cada resposta estão no anexo, no fim deste documento. Para ver um exemplo preenchido, abra System Monitor, Contratos da API, e toque em um endpoint.

## Regras gerais

- Prefixo: `/api/v1`. Endereço padrão: `http://127.0.0.1:8000`.
- Escute só em `127.0.0.1`. A interface recusa outros endereços.
- Formato: JSON em UTF-8. Números como número, nunca como texto. Use `null` quando não houver valor; JSON não aceita `NaN`.
- Datas: ISO 8601 em UTC, ou o formato do SQLite `AAAA-MM-DD HH:MM:SS`, lido como UTC.
- Autenticação: a interface não envia chaves. Credenciais ficam no backend.

Resposta com sucesso:

```
{
  "meta": { "provenance": "SIMULACAO", "generated_at": "2026-06-30T20:00:00Z" },
  "data": { }
}
```

`meta.provenance` aceita `SIMULACAO` (conta virtual), `HISTORICO` (candles e backtests), `OBSERVADO` (estado do sistema), `REFERENCIA` e `DEMO`. Sem ele, a tela mostra "ORIGEM NÃO INFORMADA".

Resposta com erro:

```
{ "error": { "message": "Texto que a pessoa vai ler." } }
```

| Resposta | O que a interface mostra |
| --- | --- |
| 200 com `data` | Os dados |
| 200 com `data` nulo ou lista vazia, ou 204 | Dados indisponíveis |
| 404 ou 501 | Módulo ainda não implementado |
| Outro 4xx ou 5xx | Erro, com `error.message` |
| Sem resposta | Backend desconectado |

## Portas diferentes: CORS

A página em `http://127.0.0.1:8080` e a API em `:8000` são origens diferentes. O navegador só libera a leitura se a API responder:

```
Access-Control-Allow-Origin: http://127.0.0.1:8080
Access-Control-Allow-Headers: Content-Type
Access-Control-Allow-Methods: GET, POST, OPTIONS
```

Responda também ao pedido `OPTIONS`, com 204. Não use `*`. Alternativa mais simples: o próprio backend entrega a pasta `frontend/`. Nesse caso deixe o endereço vazio em Configurações.

No backend, confira também os cabeçalhos `Host` e `Origin`: outra página aberta no navegador pode tentar chamar a API local.

## Sistema

| Endpoint | Conteúdo | Origem no núcleo |
| --- | --- | --- |
| GET /health | `app`, `version`, `mode`, `execution` | `config/settings.py` |
| GET /system/modules | Lista de `id`, `state`, `detail` | Nada ainda |
| GET /system/events | Lista de `at`, `level`, `source`, `message` | Nada ainda |
| GET /system/resources | `cpu_pct`, `memory_mb`, `memory_pct`, `disk_free_mb`, `database_mb`, `uptime_s`, todos opcionais | Nada ainda |

- `execution` precisa ser `DISABLED`. Qualquer outro valor gera um alerta em todas as telas.
- `state` aceita `OPERACIONAL`, `DEGRADADO`, `ERRO`, `NAO_CONECTADO`, `PLANEJADO`, `DESATIVADO`. Os `id` estão em `MODULES`, em `config/modules.registry.js`.
- `level` aceita `info`, `aviso`, `erro`.

## Conta simulada

| Endpoint | Conteúdo | Origem no núcleo |
| --- | --- | --- |
| GET /account | Avaliação da conta | `SimulationEngine.get_account_valuation(prices)`, com `get_drawdown()` e `get_daily_realized_pnl()` |
| GET /account/equity | Fotografias de patrimônio, da mais antiga à mais nova. Parâmetro `limit` | `SimulationEngine.get_equity_history(limit)` |
| GET /account/positions | Posições. Parâmetro `status`: `OPEN` ou `CLOSED` | Tabela `sim_positions` |
| GET /account/events | Aberturas e fechamentos. Parâmetro `limit` | Tabela `sim_events` |

- `/account` devolve os campos de `get_account_valuation` mais `peak_equity`, `drawdown_amount`, `drawdown_pct`, `max_drawdown_pct`, `daily_realized_pnl`, `currency` e `valued_at`.
- `drawdown_pct` é positivo, como no núcleo. A interface inverte o sinal ao desenhar.
- Posições abertas precisam de `mark_price` e `unrealized_net_pnl`. O preço vem do último candle gravado.
- `get_equity_history` aceita `limit` de 1 a 10000.
- Um GET não pode chamar `record_equity_snapshot`: esse método grava no banco.

## Mercados e análise

| Endpoint | Conteúdo | Origem no núcleo |
| --- | --- | --- |
| GET /markets/assets | Lista de `symbol`, `name`, `asset_class`, `currency`, `in_core`, `last`, `previous_24h`, `high_24h`, `low_24h`, `volume_24h`, `spark` | `ASSETS` em `markets/data_feed.py` |
| GET /markets/candles | `asset`, `interval`, `candles`. Parâmetros `asset`, `interval`, `limit` | Tabela `market_candles` |
| GET /analysis/latest | Relatório da última varredura, sem mudar os nomes dos campos | Retorno de `CentralOrchestrator.run_once` |
| GET /decisions | Lista de `id`, `asset`, `action`, `created_at`, `reason`. Parâmetros `limit`, `only=direcionais` | Tabela `decisions` |

- Cada candle é uma lista: `[abertura_ms, abertura, máxima, mínima, fechamento, volume]`.
- `asset_class` aceita `cripto`, `forex`, `acoes`, `indices`, `commodities`.
- `/analysis/latest` devolve o último relatório guardado. Não pode chamar `run_once`: ele grava decisões e pode abrir posições simuladas.
- `reason` pode ir como o texto JSON gravado pelo núcleo ou já como objeto.

## Risco

| Endpoint | Conteúdo | Origem no núcleo |
| --- | --- | --- |
| GET /risk/limits | Constantes de configuração, somente leitura | `config/settings.py` |
| GET /risk/state | `gate` com `status` e `reason`, limites e consumo | `RiskManager` e `SimulationEngine` |
| GET /risk/decisions | Avaliações de risco com desfecho. Parâmetro `limit` | Tabela `decisions`, campo `risk_assessment` |
| POST /risk/evaluate | Corpo: `asset`, `side`, `entry`, `stop`. Resposta igual à de `RiskManager.evaluate` | `RiskManager.evaluate` |

- `gate.status` aceita `LIBERADO_PARA_SIMULACAO` e `BLOQUEADO`. `reason` usa os códigos do núcleo: `LIMITE_DIARIO_ATINGIDO`, `LIMITE_DE_EXPOSICAO_ATINGIDO`, `SALDO_DISPONIVEL_INSUFICIENTE`, `QUANTIDADE_INSUFICIENTE`.
- `/risk/evaluate` é só cálculo. Não pode registrar decisão nem abrir posição.
- Um `ValueError` do núcleo deve virar resposta 422 com a mensagem em `error.message`.

## Pesquisa

| Endpoint | Conteúdo | Origem no núcleo |
| --- | --- | --- |
| GET /strategies | Biblioteca, com regras, parâmetros e versões | Nada ainda |
| GET /strategies/experiments | Avaliações por estratégia e ativo | Nada ainda |
| POST /backtests | Corpo: `strategy_id`, `asset`, `interval`, `from`, `to`, `params`, `initial_capital`, `fee_rate`, `slippage_rate`, `oos_pct` | Nada ainda |

- `origin` de estratégia aceita `core` (está no código do núcleo) e `demo`. `stage` aceita `ideia`, `pesquisa`, `backtest`, `validacao`, `simulacao`, `arquivada`.
- `from` e `to` em milissegundos UTC. Taxas em fração: `0.001` é 0,10%.
- O backtest devolve `id`, `request`, `nature`, `bars`, `split_at`, `metrics`, `in_sample`, `out_of_sample`, `equity`, `benchmark`, `trades`.
- `max_drawdown_pct` do backtest é negativo.
- `metrics` tem `total_return_pct`, `max_drawdown_pct`, `sharpe`, `sortino`, `profit_factor`, `win_rate_pct`, `expectancy`, `trades`, `wins`, `losses`, `avg_win`, `avg_loss`, `best`, `worst`, `final_equity`, `costs`, `exposure_time_pct`. Use `null` no que não puder ser calculado.
- Um backtest não pode usar a conta simulada nem gravar em `sim_positions`.

## IA

| Endpoint | Conteúdo | Origem no núcleo |
| --- | --- | --- |
| GET /ai/models | Lista de `id`, `name`, `role`, `state`, `active` | Nada ainda |
| GET /ai/threads | Reservado: nenhuma tela usa ainda | Nada ainda |
| GET /ai/reports | Lista de `id`, `created_at`, `kind`, `title`, `paragraphs`, `facts`, `refs` | Nada ainda |
| GET /ai/hypotheses | Lista de `id`, `text`, `origin`, `status`, `evidence`, `next` | Nada ainda |
| POST /ai/messages | Corpo: `text`, `thread_id`. Resposta: `model`, `title`, `paragraphs`, `facts`, `refs` | Nada ainda |

- A IA é consultiva. O processo que atende estes endpoints não deve ter acesso de escrita ao banco financeiro nem aos limites.
- `facts` é uma lista de pares `[rótulo, valor]`. `refs` é uma lista de `label` e `to`, em que `to` é uma rota da interface, como `risco/auditoria`.
- `state` de modelo aceita `ATIVO`, `PRONTO`, `ERRO`, `NAO_CONFIGURADO`.

## Conhecimento

| Endpoint | Conteúdo | Origem no núcleo |
| --- | --- | --- |
| GET /knowledge/items | Lista de `id`, `type`, `title`, `authors`, `year`, `source`, `doi`, `topics`, `note` | Nada ainda |
| GET /knowledge/search | Lista de `id`, `score`, `excerpt`. Parâmetro `q` | Nada ainda |
| GET /knowledge/index | `items`, `documents_indexed`, `chunks`, `embedding_model`, `last_run` | Nada ainda |

`type` aceita `artigo`, `livro`, `metodo`, `indicador`, `estrategia`, `documentacao`.

## Evolução

| Endpoint | Conteúdo | Origem no núcleo |
| --- | --- | --- |
| GET /learning/experiments | Hipótese, mudança, veredito, efeito, intervalo de 95%, `t_stat` e resultado por ativo | Nada ainda |
| GET /learning/versions | Métricas e curva por versão | Nada ainda |
| GET /learning/criteria | Critérios de promoção por estratégia, com `passed` verdadeiro, falso ou nulo | Nada ainda |
| GET /learning/changelog | Lista de `date`, `kind`, `title`, `text` | Nada ainda |
| GET /learning/models | Avaliações de modelos de IA | Nada ainda |

`kind` do registro aceita `versao`, `evidencia`, `rejeicao`, `estrategia`.

`verdict` aceita `SUPORTADA`, `REFUTADA`, `INCONCLUSIVA`, `ABERTA`.

## Fora do contrato, por decisão

- Enviar, agendar ou cancelar ordem.
- Mudar limite de risco ou liberar o Risk Gate.
- Alterar ou apagar registro financeiro.
- Promover estratégia ou trocar o modelo de IA ativo.

O cliente HTTP recusa caminhos com `order`, `ordem`, `trade`, `execute`, `buy`, `sell`, `override`, `bypass`, `withdraw` ou `transfer`, mesmo que entrem no registro por engano. Uma mudança futura em limites precisa de autorização explícita no backend e de um contrato próprio.

## Ordem sugerida de implementação

1. `/health`, `/risk/limits`, `/risk/state`, `/account`, `/account/equity` e `/account/positions`: ligam o Dashboard e o Risk Management.
2. `/markets/assets`, `/markets/candles`, `/analysis/latest`, `/decisions` e `/risk/decisions`.
3. `/system/modules`, `/system/events` e `/system/resources`.
4. Pesquisa, conhecimento, evolução e IA, conforme cada módulo existir.

## Anexo: campos de cada resposta

Gerado a partir das respostas do modo demonstrativo, que passam pelo mesmo adaptador. Mostra o conteúdo de `data`. "Lista de lista de número" é uma tabela sem nomes de coluna, como os candles.

### GET /health

```
{
  app: texto
  version: texto
  mode: texto
  execution: texto
}
```

### GET /system/modules

```
lista de {
  id: texto
  state: texto
  detail: nulo
}
```

### GET /system/events

```
lista de {
  at: texto
  level: texto
  source: texto
  message: texto
}
```

### GET /system/resources

```
{
  cpu_pct: número ou nulo
  memory_mb: número ou nulo
  memory_pct: número ou nulo
  disk_free_mb: número ou nulo
  database_mb: número ou nulo
  uptime_s: número ou nulo
}
```

### GET /account

```
{
  name: texto
  initial_balance: número
  cash_balance: número
  reserved_exposure: número
  realized_net_pnl: número
  realized_gross_pnl: número
  unrealized_gross_pnl: número
  unrealized_net_pnl: número
  estimated_exit_fees: número
  equity: número
  equity_reconciliation: número
  reconciliation_difference: número
  open_positions: número
  closed_positions: número
  positions: lista de {
    position_id: número
    asset: texto
    side: texto
    quantity: número
    entry_price: número
    mark_price: número
    hypothetical_exit_price: número
    entry_fee: número
    estimated_exit_fee: número
    unrealized_gross_pnl: número
    unrealized_net_pnl: número
  }
  execution: texto
  peak_equity: número
  drawdown_amount: número
  drawdown_pct: número
  max_drawdown_pct: número
  daily_realized_pnl: número
  currency: texto
  valued_at: texto
}
```

### GET /account/equity

```
lista de {
  id: número
  account_id: número
  created_at: texto
  equity: número
  cash_balance: número
  reserved_exposure: número
  realized_net_pnl: número
  unrealized_net_pnl: número
  open_positions: número
  peak_equity: número
  drawdown_amount: número
  drawdown_pct: número
}
```

### GET /account/positions

```
lista de {
  id: número
  account_id: número
  asset: texto
  side: texto
  quantity: número
  entry_price: número
  entry_notional: número
  entry_fee: número
  opened_at: texto
  status: texto
  closed_at: texto ou nulo
  exit_price: número ou nulo
  gross_pnl: número ou nulo
  net_pnl: número ou nulo
  stop_price: número
  mark_price: número ou nulo
  unrealized_net_pnl: número ou nulo
  close_reason: texto (opcional)
}
```

### GET /account/events

```
lista de {
  id: número
  account_id: número
  position_id: número
  action: texto
  asset: texto
  side: texto
  quantity: número
  execution_price: número
  fee: número
  gross_pnl: número
  net_pnl: número
  created_at: texto
}
```

### GET /markets/assets

```
lista de {
  symbol: texto
  name: texto
  asset_class: texto
  currency: texto
  in_core: sim/não
  last: número
  previous_24h: número
  high_24h: número
  low_24h: número
  volume_24h: número
  spark: lista de número
}
```

### GET /markets/candles

```
{
  asset: texto
  interval: texto
  candles: lista de lista de número
}
```

### GET /analysis/latest

```
{
  sistema: texto
  modo: texto
  inicio_utc: texto
  execucao_real: texto
  resultados: lista de {
    ativo: texto
    preco: número
    regime: texto
    sinal: texto
    rsi: número
    volatilidade: número
    atr: número
    atr_period: número
    atr_stop_multiplier: número
    stop_inicial: número ou nulo
    idade_ohlc_segundos: número
    pontuacao: número
    direcao: texto
    status: texto
    registro_id: número
    candles_novos: número
    idade_dados_segundos: número
    risk_status: texto
    risk_assessment: {
      status: texto
      capital: número
      side: texto
      risco_original: número
      risco_efetivo: número
      limite_diario: número
      perda_acumulada: número
      pnl_realizado_diario: número
      perda_diaria_restante: número
      preco_entrada_estimado: número
      preco_stop_estimado: número
      perda_por_unidade: número
      custos_estimados: número
      quantidade_calculada: número
      exposicao: número
      exposicao_atual: número
      exposicao_restante: número
      saldo_disponivel: número
      perda_potencial: número
      execution: texto
    } ou nulo
    elegivel_para_simulacao: sim/não
    simulation_status: texto
    simulation_position: nulo
    simulation_error: texto ou nulo
    execution: texto
  }
  erros: lista
  fim_utc: texto
}
```

### GET /decisions

```
lista de {
  id: número
  asset: texto
  action: texto
  created_at: texto
  reason: texto
}
```

### GET /risk/limits

```
{
  MODE: texto
  MAX_DAILY_LOSS_PERCENT: número
  MAX_TRADE_RISK_PERCENT: número
  MAX_EXPOSURE_PERCENT: número
  ATR_PERIOD: número
  ATR_STOP_MULTIPLIER: número
  initial_balance: número
  fee_rate: número
  slippage_rate: número
  source: texto
  editable: sim/não
}
```

### GET /risk/state

```
{
  gate: {
    status: texto
    reason: nulo
  }
  capital: número
  limite_diario: número
  perda_acumulada: número
  pnl_realizado_diario: número
  limite_exposicao: número
  exposicao_atual: número
  risco_por_operacao: número
  saldo_disponivel: número
  evaluated_at: texto
  execution: texto
}
```

### GET /risk/decisions

```
lista de {
  id: número
  asset: texto
  side: texto
  created_at: texto
  simulation_status: texto
  simulation_error: texto ou nulo
  stop: número
  risk_assessment: {
    status: texto
    capital: número (opcional)
    side: texto (opcional)
    risco_original: número (opcional)
    risco_efetivo: número (opcional)
    limite_diario: número
    perda_acumulada: número
    pnl_realizado_diario: número
    perda_diaria_restante: número (opcional)
    preco_entrada_estimado: número (opcional)
    preco_stop_estimado: número (opcional)
    perda_por_unidade: número (opcional)
    custos_estimados: número (opcional)
    quantidade_calculada: número (opcional)
    exposicao: número (opcional)
    exposicao_atual: número (opcional)
    exposicao_restante: número (opcional)
    saldo_disponivel: número (opcional)
    perda_potencial: número (opcional)
    execution: texto
    reason: texto (opcional)
  }
}
```

### POST /risk/evaluate

```
{
  status: texto
  capital: número
  side: texto
  risco_original: número
  risco_efetivo: número
  limite_diario: número
  perda_acumulada: número
  pnl_realizado_diario: número
  perda_diaria_restante: número
  preco_entrada_estimado: número
  preco_stop_estimado: número
  perda_por_unidade: número
  custos_estimados: número
  quantidade_calculada: número
  exposicao: número
  exposicao_atual: número
  exposicao_restante: número
  saldo_disponivel: número
  perda_potencial: número
  execution: texto
}
```

### GET /strategies

```
lista de {
  id: texto
  name: texto
  family: texto
  origin: texto
  stage: texto
  version: texto
  path: texto (opcional)
  summary: texto
  rules: lista de texto
  indicators: lista de texto
  params: lista de {
    key: texto
    label: texto
    default: número
    min: número
    max: número
    step: número
    unit: texto
  }
  versions: lista de {
    version: texto
    date: texto
    status: texto
    params: {
      fast: número (opcional)
      slow: número (opcional)
      spread: número (opcional)
      upper: número (opcional)
      lower: número (opcional)
      entry: número (opcional)
      exit: número (opcional)
      look: número (opcional)
      k: número (opcional)
      maxVol: número (opcional)
      low: número (opcional)
      high: número (opcional)
      q: número (opcional)
      n: número (opcional)
    }
    note: texto
  }
  runnable: sim/não
}
```

### GET /strategies/experiments

```
lista de {
  id: texto
  strategy_id: texto
  strategy_name: texto
  version: texto
  asset: texto
  interval: texto
  bars: número
  metrics: {
    total_return_pct: número
    max_drawdown_pct: número
    sharpe: número
    sortino: número
    profit_factor: número
    win_rate_pct: número
    expectancy: número
    trades: número
    wins: número
    losses: número
    avg_win: número
    avg_loss: número
    best: número
    worst: número
    final_equity: número
    costs: número
    exposure_time_pct: número
  }
  oos_sharpe: número
}
```

### POST /backtests

```
{
  id: texto
  request: {
    strategy_id: texto
    strategy_name: texto
    version: texto
    params: {
      fast: número
      slow: número
      spread: número
      upper: número
      lower: número
    }
    asset: texto
    interval: texto
    initial_capital: número
    fee_rate: número
    slippage_rate: número
    oos_pct: número
    from: número
    to: número
  }
  nature: texto
  bars: número
  metrics: {
    total_return_pct: número
    max_drawdown_pct: número
    sharpe: número
    sortino: número
    profit_factor: número
    win_rate_pct: número
    expectancy: número
    trades: número
    wins: número
    losses: número
    avg_win: número
    avg_loss: número
    best: número
    worst: número
    final_equity: número
    costs: número
    exposure_time_pct: número
  }
  in_sample: {
    total_return_pct: número
    max_drawdown_pct: número
    sharpe: número
    sortino: número
    profit_factor: número
    win_rate_pct: número
    expectancy: número
    trades: número
    wins: número
    losses: número
    avg_win: número
    avg_loss: número
    best: número
    worst: número
  }
  out_of_sample: {
    total_return_pct: número
    max_drawdown_pct: número
    sharpe: número
    sortino: número
    profit_factor: número
    win_rate_pct: número
    expectancy: número
    trades: número
    wins: número
    losses: número
    avg_win: número
    avg_loss: número
    best: número
    worst: número
  }
  split_at: número
  equity: lista de lista de número
  benchmark: lista de lista de número
  trades: lista de {
    id: número
    side: texto
    opened_at: número
    closed_at: número
    entry_price: número
    exit_price: número
    stop_price: número
    quantity: número
    gross_pnl: número
    net_pnl: número
    bars: número
    exit_reason: texto
  }
}
```

### GET /ai/models

```
lista de {
  id: texto
  name: texto
  kind: texto
  role: texto
  state: texto
  active: sim/não
}
```

### GET /ai/threads

Reservado. Nenhuma tela usa este endpoint ainda: as conversas ficam no navegador. O formato será definido com o backend.

### GET /ai/reports

```
lista de {
  id: texto
  created_at: texto
  kind: texto
  title: texto
  paragraphs: lista de texto
  facts: lista de lista de texto
  refs: lista de {
    label: texto
    to: texto
  }
}
```

### GET /ai/hypotheses

```
lista de {
  id: texto
  text: texto
  origin: texto
  status: texto
  evidence: texto ou nulo
  next: texto
}
```

### POST /ai/messages

```
{
  model: texto
  title: texto
  paragraphs: lista de texto
  facts: lista de lista de texto
  refs: lista de {
    label: texto
    to: texto
  }
}
```

### GET /knowledge/items

```
lista de {
  id: texto
  type: texto
  title: texto
  authors: texto
  year: número ou nulo
  source: texto
  doi: texto ou nulo
  topics: lista de texto
  note: texto
  formula: texto (opcional)
  core: sim/não (opcional)
  local: texto (opcional)
}
```

### GET /knowledge/search

```
lista de {
  id: texto
  score: número
  excerpt: texto ou nulo
}
```

### GET /knowledge/index

```
{
  items: número
  documents_indexed: número
  chunks: número
  embedding_model: nulo
  last_run: nulo
}
```

### GET /learning/experiments

```
lista de {
  id: texto
  date: texto
  strategy_id: texto
  strategy_name: texto
  title: texto
  hypothesis: texto
  change: texto
  expected: texto
  verdict: texto
  effect_bps_per_bar: número
  ci95_bps: lista de número
  t_stat: número
  observations: número
  results: lista de {
    asset: texto
    baseline: {
      oos_sharpe: número
      return_pct: número
      trades: número
    }
    candidate: {
      oos_sharpe: número
      return_pct: número
      trades: número
    }
  }
}
```

### GET /learning/versions

```
lista de {
  strategy_id: texto
  strategy_name: texto
  versions: lista de {
    version: texto
    date: texto
    status: texto
    note: texto
    params: {
      fast: número (opcional)
      slow: número (opcional)
      spread: número (opcional)
      upper: número (opcional)
      lower: número (opcional)
      entry: número (opcional)
      exit: número (opcional)
      look: número (opcional)
      k: número (opcional)
      maxVol: número (opcional)
      low: número (opcional)
      high: número (opcional)
      q: número (opcional)
      n: número (opcional)
    }
    metrics: {
      return_pct: número
      max_drawdown_pct: número
      sharpe_in: número
      sharpe_out: número
      trades: número
      profit_factor: número
    }
    equity: lista de lista de número
  }
}
```

### GET /learning/criteria

```
lista de {
  strategy_id: texto
  strategy_name: texto
  stage: texto
  checks: lista de {
    id: texto
    label: texto
    rule: texto
    observed: texto
    passed: sim/não ou nulo
  }
}
```

### GET /learning/changelog

```
lista de {
  date: texto
  kind: texto
  title: texto
  text: texto
}
```

### GET /learning/models

```
lista de {
  id: texto
  name: texto
  metric: texto (opcional)
  value: texto ou número (opcional)
}
```
