# INVEST AI — relatório de progresso integral

**Data:** 25 de dezembro de 2026  
**Base:** cópia local consolidada do arquivo modular enviado, com núcleo legado e cinco pacotes.  
**Estado operacional:** SIMULATION / advisory-only.

## Resultado desta rodada

A cópia foi ampliada e validada em Linux com Python 3.13.5 e pytest 9.0.2. A suíte completa passou com **626 testes e 214 subtestes**; a compilação de todos os diretórios também passou. Sob `-W always::ResourceWarning`, não foram emitidos avisos de recursos. A cobertura branch agregada dos cinco pacotes modulares foi **90,3%** (3.242 instruções e 1.154 ramificações); a cobertura não inclui os diretórios legados `core/`, `simulation/` e `markets/`.

## O que foi acrescentado ou reforçado

### CORE / persistência
- Migrações SQLite serializadas com `BEGIN IMMEDIATE` antes de ler/aplicar a versão.
- Backup/restauração via API nativa SQLite com snapshot consistente, verificação `integrity_check` + `foreign_key_check`, destino sem sobrescrita implícita e publicação atômica.
- Execução atômica das instruções de migração, sem `executescript` induzir commit implícito.
- Testes de dois workers concorrentes, rollback integral e validação de checksum.
- Fechamento explícito de conexões em armazenamento e código legado; smoke tests sem `ResourceWarning`.
- Configuração SIMULATION-only preservada.

### DATA / ingestão multi-mercado
- Validação estrita contra NaN, infinito, booleanos, overflow, OHLC inconsistente e timestamps inválidos.
- CSV local com colunas temporais epoch-ms ou ISO-8601 com fuso, cabeçalho/linhas validados e suporte explícito a classe do ativo.
- Persistência de `asset_class` e `adjusted` em SQLite e migração de schemas antigos.
- Testes de HTTP com respostas inválidas, timeouts, 429/503 e falhas sem inventar dados.

### QUANT / pesquisa quantitativa
- Indicadores e métricas endurecidos contra entradas não finitas, booleanas, períodos inválidos e overflow.
- Backtester LONG/SHORT com colateral simplificado 1:1, stop conservador, gaps e custos declarados.
- Estratégias existentes podem emitir SHORT somente quando `allow_short` for ativado; padrão anterior preservado.
- Walk-forward sem lacunas nem sobreposição de janelas de teste.
- Novo `BlockBootstrap`: reamostragem histórica em blocos circulares, seed reproduzível, distribuição de equity/retorno, percentis, VaR/CVaR empíricos e drawdown máximo por caminho.

### RISK / proteção de capital
- Auditoria JSON estrita e cadeia de hash serializada por transação.
- Risk Gate verifica estrutura e HMAC antes de expor incompatibilidade da conta.
- Revalidação de risco ocorre sob a transação de escrita SQLite que protege nonce e abertura.
- Stops em posições abertas só podem ser apertados: LONG sobe o stop; SHORT reduz o stop.
- Abertura e fechamento rejeitam preço, notional, taxa, PnL e caixa fora da faixa numérica antes de persistir alterações.
- Pré-flight de carteira inclui risco e notional pendentes.
- Novo `PortfolioStressTester`: cenários por símbolo ou fallback `*`, impacto separado por ativo, posições LONG/SHORT, perda sobre capital e sinalização de capital esgotado/negativo.

### BRAIN / pesquisa e consultoria
- Validação estrita de indicadores e símbolos na camada Advisor.
- Escritas serializadas, aprendizado idempotente, evidência e memória com validações mais rigorosas.
- Limite preservado: RAG é extrativo e o Advisor é determinístico; não foi integrado LLM nesta rodada.

### Engenharia / qualidade
- Script `scripts/run_quality.sh`, metadados `pyproject.toml`, dependências de desenvolvimento e workflow de CI Python 3.11–3.14.
- Documentação consolidada de arquitetura, segurança, roadmap e procedimento Termux.
- READMEs dos pacotes atualizados; relatórios originais foram marcados como históricos para evitar afirmações antigas conflitantes.

## Evidência de validação

Os números e comandos completos estão em `TEST_RESULTS.txt`. Foram executados:

- `python -m compileall -q ...` para todos os diretórios de código e testes.
- `python -m pytest -q -W always::ResourceWarning`: 618 passed, 214 subtests passed.
- `python -m pytest -q --cov --cov-report=term-missing -W always::ResourceWarning`: mesma suíte, cobertura agregada de 90,3% nos cinco pacotes.
- `bash scripts/run_quality.sh`: aprovado.
- ZIP final extraído em diretório limpo: compilação e suíte repetidas com 626/214 aprovados; manifesto SHA-256, integridade ZIP e `patch --dry-run` aprovados.
- Smoke tests `test_market`, `test_risk`, `test_risk_advanced` e `test_strategy_lab`: aprovados.

## O que ainda falta

1. **Termux real:** executar toda a suíte no Android com a versão de Python/SQLite instalada no aparelho, e testar restart/crash, política de retenção externa e restauração após encerramento abrupto. Backup/restore por snapshot SQLite já está implementado e testado em Linux.
2. **Rede/dados:** contratos versionados e testes periódicos contra KuCoin/Binance; ingestão incremental com checkpoint, rate-limit, retry/backoff, WebSocket e reconciliação de fontes.
3. **Mercados tradicionais:** calendário/sessões, feriados, corporate actions, dividendos, splits e validação de adjusted por provedor.
4. **Quant avançado:** backtest multiativo com caixa compartilhado; custos e execução por classe; purged/embargoed CV; estabilidade de regime; correção para múltiplos testes; atribuição e benchmark.
5. **Risco avançado:** stress por correlação/fatores, gaps dependentes de liquidez, convexidade, VaR/CVaR histórico completo e cenários de contraparte.
6. **BRAIN:** provider LLM opcional com isolamento e proteção contra prompt injection, embeddings avaliados e trilha de evidências; nenhum desses componentes pode ganhar autoridade de execução.
7. **CI remoto:** workflow foi escrito, mas precisa de execução real no GitHub e revisão do resultado por matriz de Python.
8. **Integração externa:** paper trading em sandbox, isolado e desligado por padrão, somente após especificação do provedor e testes contratuais. Negociação real permanece fora desta entrega.

## Limites e integridade da entrega

- A cobertura reportada é apenas dos cinco pacotes `investai_*`, não de todo o código legado.
- Block bootstrap reamostra a distribuição histórica observada; não é previsão, não prova edge e não garante que regimes futuros se pareçam com a amostra.
- Stress testing implementado é linear de primeira ordem; não representa opções, funding, margem, liquidação, impacto, borrow ou profundidade.
- Backtest SHORT usa colateral 1:1, não derivativos alavancados.
- Os testes locais não demonstram que APIs públicas estejam disponíveis nem substituem o teste no dispositivo.
- A cópia ZIP não contém metadados Git para declarar novo commit ou push. Nenhum merge ou alteração na branch `main` foi realizado.
- Nenhuma credencial de corretora foi adicionada e nenhuma negociação real foi habilitada.
