# Estado da arquitetura — 25/12/2026

## Base avaliada

A entrega de trabalho é uma cópia local consolidada do pacote modular recebido, incluindo `core/`, `simulation/`, `markets/`, os cinco pacotes `investai_*` e suas suítes. Esta cópia não contém metadados Git suficientes para provar um novo commit remoto. Nenhuma alteração foi enviada ou mesclada em `main`.

## Camadas e capacidade

| Área | Capacidade presente | Fronteira / lacuna ainda aberta |
|---|---|---|
| CORE | Configuração SIMULATION-only, contratos, SQLite, WAL, migrações com checksum, transação serializada, backup/restauração verificados, logs, relógio e health registry | Ainda precisa de teste nativo Android, recuperação após encerramento abrupto e política externa de retenção |
| DATA | REST público KuCoin/Binance, fonte sintética explícita, CSV local, OHLCV rigoroso, gap/dedup/qualidade, persistência de classe do ativo e adjusted | Sem WebSocket/streaming, ingestão incremental robusta, calendário de bolsa, corporate actions, reconciliação de fontes e SLA de provedores |
| QUANT | SMA/EMA/RSI/ATR/Bollinger, estratégias MA/RSI/breakout, sinais LONG/SHORT opcionais, backtest LONG/SHORT simplificado, custos, métricas validadas e walk-forward sem sobreposição | Shorts são modelo de colateral 1:1, não derivativos; sem microestrutura, slippage dinâmico, funding/borrow, multiativos simultâneos, otimização robusta e testes estatísticos múltiplos |
| RISK | Fachada para o Risk Gate legado, autorização HMAC, sizing ATR/Kelly/volatilidade, risco/exposição agregados, limites de carteira consultivos/preflight, log de auditoria encadeado e stress testing determinístico | Não é motor independente de liquidação/derivativos; políticas exigem calibração e validação; falta stress testing mais amplo e cenário de gap extremo multiativo |
| BRAIN | Pesquisa/indexação, KB, TF-IDF, RAG extrativo com citações, evidência, aprendizagem EMA, memória, registry de modelos e Advisor determinístico | Sem LLM local/nuvem, embeddings ou agente autônomo; recomendação não é previsão nem prova de edge |
| LEGADO | Conta/simulação, regras de risco e motor de posição existentes; Risk Gate endurecido em cópia | Ainda requer regressão em Termux e revisão da interoperabilidade final com todos os pacotes |

## Melhorias nesta rodada de continuidade

- Auditoria encadeada: serialização JSON estrita, eventos concorrentes serializados por transação e testes de integridade.
- Risk Gate: verificação estrutural/HMAC antes da checagem de conta; stops existentes só podem ser apertados; abertura/fechamento rejeitam estouros antes de mutações.
- Stress testing: cenários por símbolo ou fallback explícito, PnL LONG/SHORT, perda relativa ao capital e alerta de capital comprometido.
- Quant: block bootstrap em blocos circulares com seed reproduzível, percentis, VaR/CVaR empíricos e drawdown máximo por caminho.
- Dados: validação de overflow/NaN/inf, timestamp integral, persistência `asset_class` e `adjusted`, migração de schema antigo, importação CSV estrita.
- Quant: simulação LONG/SHORT, testes de stops/gaps, sizing direcional, walk-forward sem lacunas/sobreposição, métricas e indicadores com validação numérica.
- Risco: risco pendente incorporado ao preflight, fallback de risco por stop para posições existentes, serialização de abertura e transações de migração.
- BRAIN: entradas de pesquisa/evidência/memória com validação estrita, aprendizado idempotente e advisor que rejeita indicadores/símbolos malformados.
- CORE/integração: fechamento explícito de conexões, corrida de migração coberta, backup/restore SQLite com verificação de integridade, e script/CI de qualidade adicionados.

## Estado de validação

A suíte integral final registrou **626 testes + 214 subtestes aprovados**, sem `ResourceWarning`. `compileall`, o script `bash scripts/run_quality.sh` e quatro smoke tests legados também passaram. Cobertura branch agregada dos cinco pacotes modulares: **90,3%** (3.242 instruções / 1.154 ramificações medidas). A cobertura não inclui `core/`, `simulation/` e `markets/`. Ambiente: Linux, Python 3.13.5, pytest 9.0.2. Evidência detalhada em `TEST_RESULTS.txt` e `RELATORIO_PROGRESSO_INTEGRAL.md`.

Ambiente de desenvolvimento usado nas rodadas anteriores: Linux, Python 3.13.5, pytest. **Não é validação no Termux** e não prova disponibilidade atual das APIs públicas.
