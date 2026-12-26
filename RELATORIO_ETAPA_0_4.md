# Relatório técnico — INVEST AI 0.4.0

Data: 25/12/2026  
Base: cópia consolidada 0.2.0 recebida na conversa  
Estado: SIMULATION / advisory-only

## Resumo executivo

Esta rodada avançou em três frentes: coleta incremental de dados, pesquisa quantitativa multiativo e controle de concentração multidimensional de carteira. As mudanças foram aplicadas sobre uma cópia de trabalho, com backups dos arquivos alterados e testes de regressão. Não houve alteração remota no GitHub.

## DATA — ingestão incremental

Novo módulo `investai_data.ingest`:

- Checkpoint por fonte/símbolo/timeframe.
- Checkpoint só avança depois de a coleta ser validada e persistida.
- Candles e checkpoint são gravados na mesma transação SQLite `BEGIN IMMEDIATE`.
- Falha antes do commit reverte os dois; repetição é idempotente via UPSERT.
- Retry exponencial limitado, jitter e filtro de erros transitórios; erros permanentes como HTTP 400 não são repetidos.
- Rate-limit configurável e thread-safe dentro da instância do ingestor.
- Testes de concorrência, rollback, repetição, retry exhaustion e limite de chamadas.
- Teste subprocess encerra o processo após inserir candles, antes do checkpoint/commit; ao reabrir, candles e checkpoint não existem e `PRAGMA integrity_check` retorna `ok`.
- Teste subprocess encerra o processo depois de executar DDL/DML da migration, antes do registro da versão; schema e tabela de migrações são revertidos e a integridade permanece `ok`.
- Teste subprocess encerra o processo após inserir a posição, quando nonce e caixa já foram alterados, mas antes do evento/commit; ao reabrir, saldo, posições, nonce e eventos permanecem intactos e `integrity_check=ok`.
- Fuzz determinístico (seed fixa) exercita 750 linhas OHLCV com tipos e números adversariais; nenhuma exceção inesperada escapou da validação.

Limite deliberado: providers atuais expõem `limit`/`end_time`, não um cursor histórico universal `start_time`. O ingestor reprocessa janela sobreposta; não declara sincronização histórica ilimitada nem streaming.

## QUANT — backtest multiativo

Novo módulo `investai_quant.portfolio_backtest`:

- Estratégia independente por símbolo e caixa compartilhado.
- Alocação determinística por força do sinal, com desempate pelo símbolo.
- Limite percentual por posição, teto de exposição bruta e máximo de posições.
- LONG e SHORT com colateral 1:1, stops, gaps, custos em entrada/saída e encerramento no último candle de cada ativo.
- As estratégias recebem somente o histórico já observado, evitando look-ahead pelo argumento de barras futuras.
- Séries com timestamps assíncronos são aceitas; o relatório alerta que métricas anualizadas podem ser enviesadas quando os intervalos não são regulares.

Limites: custos uniformes, sem conversão FX, calendário de bolsas, funding, borrow, liquidação, profundidade ou impacto de mercado. É um motor de pesquisa, não uma simulação de execução institucional.

## RISK — concentração multidimensional

`PortfolioLimits` e `PortfolioRiskManager` agora aceitam tetos opcionais por classe de ativo, setor, moeda e fator.

- Classe/setor/moeda: notional do grupo como percentual do notional bruto total.
- Fator: soma de `notional * abs(beta)` como percentual do notional bruto total.
- Metadados são fornecidos explicitamente por símbolo; nomes são normalizados sem inferir dados ausentes.
- Posição pendente entra no cálculo.
- Metadados obrigatórios ausentes ou grupo sem limite configurado geram violação; fator inválido gera erro controlado.
- Configurações de limite são normalizadas e imutáveis.

Limite crítico: continua sendo uma checagem read-only/pre-flight. Não está integrada atomicamente à abertura do `SimulationEngine`; um chamador que ignore o pre-flight não recebe esses limites adicionais. O Risk Gate por operação continua sendo a fronteira obrigatória do motor legado.

## Validação reproduzida

Ambiente: Linux x86_64, Python 3.13.5, SQLite 3.46.1, pytest 9.0.2.

- Suíte integral: **667 passed, 984 subtests passed**.
- Compilação `compileall`: aprovada.
- Testes de crash/restart em processo separado: 3 aprovados (migration, ingestão e abertura simulada).
- Cobertura combinada dos cinco pacotes modulares: **90,1%** (3.711 instruções; 1.350 ramificações medidas).
- Quatro smoke tests legados: aprovados; execução financeira permanece desativada.
- `scripts/termux_validate.sh`: executado, mas identificou Linux x86_64 e `PREFIX` ausente. Isso não é teste no Android/Termux.
- Nenhum `ResourceWarning` na suíte.

## Arquivos principais

- `investai_data/ingest.py`
- `investai_data/candles.py`
- `investai_data/tests/test_ingest.py`
- `investai_quant/portfolio_backtest.py`
- `investai_quant/tests/test_portfolio_backtest.py`
- `tests_integration/test_data_quant_risk.py`
- `investai_risk/portfolio.py`
- `investai_risk/tests/test_portfolio.py`

## Próximas etapas técnicas

1. Rodar a suíte em Termux/Android e fazer ensaio de crash/restart.
2. Implementar cursor histórico e rate-limit distribuído; depois WebSocket desacoplado.
3. Adicionar custos por classe/venue, calendário de sessão, FX e regras de corporate actions.
4. Evoluir backtest para rebalanceamento por pesos-alvo, purged/embargoed validation e atribuição de performance.
5. Versionar metadados de instrumentos e integrar limites multidimensionais à mesma transação do motor, com revisão independente.
6. Ampliar stress para gaps, liquidez, correlação em crise e risco de contraparte.

Nenhuma credencial foi adicionada, nenhuma ordem real foi enviada e `main` não foi alterada.
