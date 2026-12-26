# Relatório técnico — INVEST AI 0.6.0

**Data de consolidação:** 25/12/2026  
**Base:** INVEST AI 0.5.0, preservada sem alterações  
**Modo operacional:** SIMULATION / advisory-only  
**Ambiente testado:** Linux x86_64, Python 3.13.5, SQLite 3.46.1, pytest 9.0.2

## 1. Objetivo do incremento

Fechar as lacunas declaradas na entrega 0.5.0: enforcement transacional dos limites multidimensionais de carteira no motor simulado, reconciliação/crash recovery do fechamento e validação quantitativa mais rigorosa no Strategy Lab. Não foi habilitada execução financeira real e não foi alterado o GitHub.

## 2. RISK — integração transacional

### Implementação

- `PortfolioRiskManager.check_snapshot()` avalia uma fotografia de posições e patrimônio fornecida pelo chamador, sem abrir conexão própria ou consultar estado mutável.
- `SimulationEngine` aceita `portfolio_limits` e `portfolio_metadata_by_symbol` opcionais.
- Quando configurada, a política é persistida por conta em `sim_portfolio_risk_policy`, com JSON canônico e hash SHA-256.
- Na abertura, depois de adquirir `BEGIN IMMEDIATE`, o motor lê as posições abertas, calcula patrimônio/exposição, inclui a posição pendente e executa `check_snapshot()` na mesma transação que consome a autorização e grava caixa/posição/evento.
- Uma violação é convertida em `RiskAuthorizationError`; a transação reverte nonce, caixa, posição e evento.
- Ao reiniciar, a política é restaurada. Hash inválido ou configuração fornecida divergente causa erro explícito; não há alteração silenciosa da política.
- Metadados exigidos ou limites ausentes para grupos observados falham fechados.
- `audit_state()` verifica `PRAGMA integrity_check`, `foreign_key_check`, conciliação de caixa, notional reservado, eventos OPEN/CLOSE e uso de autorizações. O método não modifica nem corrige o banco.

### Limites ainda existentes

- A proteção multidimensional é opcional por conta para preservar contas legadas. Contas sem política mantêm o Risk Gate HMAC e os limites legados, mas não recebem automaticamente limites por classe/setor/moeda/fator.
- A alteração de política existente é recusada até migração explícita. Não foi incluído migrador automatizado/versionado nesta etapa.
- `audit_state()` é uma ferramenta de detecção; não reconstrói nem corrige estado inconsistente.
- O ORCHESTRATOR ainda não pede autorização ao RISK; continua informando `NOT_ASSESSED`. A decisão final de abertura permanece no `SimulationEngine`.

## 3. Crash recovery e integridade

Foram adicionados testes subprocesso com encerramento abrupto (`os._exit`) em dois pontos do fechamento simulado:

1. depois da atualização do caixa e antes do término da transação;
2. depois da mudança da posição para CLOSED e antes do registro final do evento.

Em ambos os casos, após reiniciar, o caixa e a posição retornam ao estado anterior, somente o evento OPEN permanece, `PRAGMA integrity_check` responde `ok` e `audit_state()` não encontra divergências. Os testes anteriores de crash na abertura, ingestão e migrations continuam na suíte.

## 4. QUANT — Strategy Lab

### Purge e embargo

- `WFConfig` agora aceita `purge_bars` e `embargo_bars`, ambos inteiros não negativos.
- Purge remove barras finais do segmento de treino.
- Embargo cria intervalo entre o fim nominal do treino e o início do teste.
- Os valores e as janelas resultantes entram nos hashes/relatórios. O padrão zero preserva compatibilidade com os experimentos antigos.

### Nested walk-forward

`StrategyLab.evaluate_nested()` exige ao menos dois candidatos allowlisted previamente registrados. Para cada janela externa, candidatos são avaliados no segmento de treino externo com walk-forward interno; o selecionado é então medido uma vez no teste externo intocado. Relatórios ficam persistidos em SQLite e nenhum candidato é promovido.

A lista de candidatos deve ser pré-registrada e permanecer fixa. O resultado depende do dataset, custos, folds e protocolo definidos.

### Comparação múltipla

`StrategyLab.compare_experiments()` restringe comparações a experimentos da mesma coorte: dataset, protocolo, símbolo, timeframe e quantidade de janelas OOS compatíveis. Calcula p-values exploratórios por circular block bootstrap e aplica correção step-down de Holm. O mínimo padrão é oito janelas OOS; amostras menores retornam `INSUFFICIENT_EVIDENCE`. Os resultados são persistidos e não há vencedor automático.

### Limites estatísticos

Circular block bootstrap + Holm não equivalem a White SPA/Reality Check ou Probability of Backtest Overfitting. A inferência é sensível à amostra, dependência serial e escolha de `block_size`; não elimina data snooping, seleção adaptativa, mudanças de regime ou necessidade de validação cross-market independente. Os indicadores permanecem ferramentas de pesquisa, não prova de edge.

## 5. Testes e qualidade

A execução final de `bash scripts/run_quality.sh --coverage` reportou:

- 727 testes aprovados;
- 1.032 subtestes aprovados;
- `compileall` aprovado;
- 90,5% de cobertura total nos seis pacotes modulares (`investai_core`, `investai_data`, `investai_quant`, `investai_risk`, `investai_brain`, `investai_orchestrator`);
- 4.582 instruções e 1.666 ramificações medidas.

Uma execução separada de `python -m pytest -q` também passou com 727 testes e 1.032 subtestes, sem sumário de warnings.

Na execução do validador local `bash scripts/termux_validate.sh`, a suíte passou com 727 testes e 1.032 subtestes, mas houve três `ResourceWarning` intermitentes sobre conexões SQLite associados ao teste `test_verified_backup_and_restore`; o teste isolado passou, assim como a suíte normal separada. Esses avisos não foram ocultados e devem ser observados em novas execuções. A validação foi executada em Linux (`PREFIX` não detectado), portanto não é teste nativo em Termux/Android.

## 6. Verificação do artefato

Verificações reproduzidas no empacotamento:

- `unzip -t INVEST_AI_0_6_0_2026-12-25.zip`: nenhum erro em dados comprimidos.
- ZIP extraído em diretório limpo: `compileall` aprovado, manifesto com 217 arquivos verificado e suíte repetida com 727 testes + 1.032 subtestes aprovados.
- `PATCH_0_6_0.diff`: `patch --dry-run -p1` aprovado e patch aplicado integralmente em cópia limpa da 0.5.0.
- Árvore atualizada pelo patch: manifesto de 217 arquivos verificado e suíte repetida com 727 testes + 1.032 subtestes aprovados.
- O manifesto exclui a si próprio e o patch para evitar autorreferência; o ZIP é entregue separadamente.

## 7. Segurança e operação

- Nenhum broker, credencial de corretora ou envio de ordem real foi habilitado.
- `execution=DISABLED`; o BRAIN e o ORCHESTRATOR permanecem consultivos.
- O Risk Gate HMAC legado segue obrigatório.
- A base 0.5.0 original foi preservada.
- Nenhum commit, push ou merge foi realizado no GitHub.

## 8. Próxima etapa recomendada

O próximo incremento deve fechar o contrato `ORCHESTRATOR ↔ RISK` de forma consultiva e versionada: snapshot explícito, status `ASSESSED / BLOCKED / NOT_ASSESSED`, hash da política e motivos auditáveis. O resultado do ORCHESTRATOR não deve criar autorização assinada nem permitir abertura; `SimulationEngine` continua sendo a barreira transacional final. Em paralelo, avançar os testes Termux nativos e ampliar validação estatística para SPA/Reality Check/PBO.
