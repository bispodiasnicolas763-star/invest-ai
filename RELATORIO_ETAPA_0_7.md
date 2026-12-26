# Relatório técnico — INVEST AI 0.7.0

**Data:** 25/12/2026  
**Base:** INVEST AI 0.6.0  
**Estado operacional:** SIMULATION / advisory-only  
**Ambiente validado:** Linux x86_64, Python 3.13.5, SQLite 3.46.1

## 1. Resultado da etapa

A etapa 0.7.0 conclui a primeira integração formal entre ORCHESTRATOR e RISK sem criar dependência direta do módulo analítico sobre o motor de risco/execução. O contrato compartilhado fica no CORE; a composição da aplicação injeta adapters do RISK; e o `SimulationEngine` conserva o enforcement transacional final.

O resultado consultivo não é autorização. O contrato impede `authorization_issued=True` e exige `execution="DISABLED"` em qualquer resultado.

## 2. Componentes implementados

### CORE — contrato tipado 1.0

Novo `investai_core.risk_contracts`:

- `RiskAssessmentRequest`: identidade da solicitação/conta, ativo, estratégia, timeframe, ação, força do sinal, preço de referência, equity, posições abertas, notional/risco pendentes, hash da política e instante do snapshot.
- `RiskAssessmentResult`: status `ASSESSED`, `BLOCKED` ou `NOT_ASSESSED`, motivo, violações, idade do snapshot e contexto correlacionável.
- Validação de números finitos, hash SHA-256, versões, timestamps com timezone e contexto não vazio.
- Congelamento recursivo de posições com `MappingProxyType` e tuplas; `to_dict()` devolve estrutura serializável sem expor mutabilidade interna.
- Resultado não pode emitir autorização nem declarar execução habilitada.

### SIMULATION — snapshot consistente

Novo `SimulationEngine.get_portfolio_risk_snapshot()` lê conta, caixa, posições abertas e política persistida na mesma transação SQLite somente-leitura. O retorno inclui versão de schema, conta, equity de referência, exposição, posições, política e hash.

**Interpretação:** o `equity` desse motor é `cash_balance + open_entry_notional`; não representa marcação a mercado nem inclui PnL não realizado. Serve como referência contábil da simulação atual, e não como patrimônio líquido de liquidação.

O snapshot pode ficar obsoleto imediatamente após a leitura. A abertura simulada reavalia a política dentro do próprio `BEGIN IMMEDIATE`; a análise consultiva nunca substitui essa checagem.

### RISK — assessor consultivo

Novo `PortfolioRiskAdvisory`:

- vincula o hash de política ao `account_id` de origem;
- recalcula SHA-256 da combinação de limites/metadados;
- verifica versão, conta, hash, frescor e relógio futuro;
- avalia posições imutáveis e proposta pendente;
- retorna `ASSESSED`, `BLOCKED` ou `NOT_ASSESSED` com motivos explícitos.

`SimulationRiskRequestBuilder` exige callback de sizing externo que retorne `pending_notional` e `pending_risk`. Não há dimensionamento presumido ou default implícito. Snapshots incompatíveis, conta ausente e modo diferente de `DISABLED` são recusados.

### ORCHESTRATOR — adapters injetados

O `AnalysisOrchestrator` aceita `risk_request_provider` e `risk_assessor` por injeção. Os dois precisam estar presentes juntos. Para cada estratégia, o orquestrador valida correspondência entre solicitação e análise: ativo, estratégia, ação, timeframe, força do sinal e preço de referência; depois valida request ID, conta, ativo, estratégia e hash na resposta.

Exceções, formatos inválidos e divergências de contexto degradam para `NOT_ASSESSED`. Os eventos carregam status, motivo e hash. Nenhuma abertura/fechamento de posição é chamada.

O runtime do pacote ORCHESTRATOR não importa `investai_risk`, `simulation`, `core` ou `markets`. A dependência entre camadas ocorre pelo contrato compartilhado no CORE e adapters compatíveis por duck typing.

### Correção adicional

`investai_risk.exposure._field()` passou a aceitar `collections.abc.Mapping`, incluindo `MappingProxyType`. Antes, o congelamento correto do snapshot fazia o calculador aceitar apenas `dict` e classificar snapshots válidos como inválidos. O caminho está coberto por testes de integração.

## 3. Validação reproduzida

| Verificação | Resultado |
|---|---:|
| Suíte completa | **765 aprovados** |
| Subtestes | **1.078 aprovados** |
| Cobertura combinada de seis pacotes modulares | **90,7%** |
| Statements medidos | 4.899 |
| Branches medidos | 1.806 |
| Compilação `compileall` | Aprovada |
| ResourceWarnings no ciclo final de cobertura | Nenhum |
| Smoke tests legados (`market`, `risk`, `risk_advanced`, `strategy_lab`) | 4/4 aprovados |
| Validação do ZIP extraído em diretório limpo | Aprovada; ZIP íntegro, 224/224 hashes, compileall e suíte 765/1.078 |
| Patch incremental aplicado sobre 0.6.0 | Aprovado; aplicação limpa, 224/224 hashes e suíte 765/1.078 |

A cobertura inclui os seis pacotes `investai_core`, `investai_data`, `investai_quant`, `investai_risk`, `investai_brain` e `investai_orchestrator`; não representa cobertura integral do código legado `core/`, `simulation/` e `markets/`.

## 4. Segurança e limitações remanescentes

1. `ASSESSED` significa que o snapshot consultado estava dentro da política naquele instante. Não é ordem, autorização, recomendação de compra/venda ou promessa de que a abertura será aceita.
2. A validação atômica final reside em `SimulationEngine.open_position`, usando a política efetivamente persistida na conta.
3. A política multidimensional ainda é opcional por conta para compatibilidade. Sua alteração exige migração explícita, ainda manual.
4. O sizing é responsabilidade de um componente externo explicitamente configurado e precisa de revisão independente; o builder não escolhe parâmetros por conta própria.
5. O motor não disponibiliza marcação a mercado neste snapshot; o `equity` é uma referência contábil simplificada, documentada acima.
6. A execução continua desligada. Nenhuma corretora, credencial, paper trading conectado ou ordem real foi ativada.
7. O validador de Termux foi executado, mas detectou Linux x86_64 e `PREFIX` ausente. Isso não é validação nativa no Android/Termux.
8. Nenhum commit, push ou merge foi feito; GitHub `main` permanece sem alterações desta etapa.

## 5. Próxima etapa sugerida

A próxima fase do esqueleto pode avançar de um assessor isolado para **governança e monitoramento de risco em ciclo contínuo**: registrar snapshots/resultados consultivos com retenção e auditoria, detectar drift da política e do modelo, monitorar frescor/qualidade de dados, comparar predição e resultado posterior e gerar alertas consultivos. Antes de qualquer paper trading conectado, essa camada deve demonstrar observabilidade e recuperação robustas no Termux.
