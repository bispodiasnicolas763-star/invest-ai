# INVEST AI — Relatório técnico da etapa 0.5.0

**Data:** 25/12/2026  
**Estado operacional:** `SIMULATION` / advisory-only  
**Base:** cópia local da versão 0.4.0  
**Escopo desta etapa:** ORCHESTRATOR, KNOWLEDGE e STRATEGY LAB.

## 1. Resultado executivo

A etapa 0.5.0 acrescenta três camadas de pesquisa e coordenação à arquitetura modular. O pipeline analítico agora consegue executar DATA → QUANT → BRAIN por ativo, a base documental preserva proveniência e ciclo de vida e o Strategy Lab registra experimentos walk-forward reproduzíveis.

Validação final reproduzida nesta cópia:

- **705 testes aprovados e 1.012 subtestes aprovados**;
- compilação `compileall` aprovada;
- **91,0% de cobertura** nos seis pacotes `investai_*`;
- 4.292 instruções e 1.542 ramificações medidas pelo coverage.py;
- suíte focalizada das três áreas: 62 testes e 42 subtestes aprovados;
- ZIP testado com `unzip -t`, sem erros de compactação;
- arquivo extraído do ZIP em diretório limpo: 705 testes e 1.012 subtestes aprovados;
- patch aplicado a uma cópia limpa da 0.4.0: 705 testes e 1.012 subtestes aprovados;
- manifesto SHA-256: 211 arquivos verificados tanto no pacote extraído quanto após aplicação do patch.

Ambiente: Linux x86_64, Python 3.13.5, SQLite 3.46.1, pytest 9.0.2 e coverage.py 7.13.3. O script `scripts/termux_validate.sh` também passou neste ambiente, mas informou `Termux PREFIX: nao detectado`. Logo, **não houve validação nativa em Termux/Android**.

## 2. ORCHESTRATOR — coordenação analítica

Novo pacote `investai_orchestrator`:

- `AnalysisOrchestrator` recebe `DataService`, estratégias QUANT e adaptadores BRAIN opcionais (RAG e Advisor).
- Executa uma rodada com até 100 símbolos, validando identificadores, timeframe, quantidade máxima de barras e fuso de `end_time`.
- Confere tipo das barras, símbolo, timeframe, ordem cronológica e ausência de timestamps duplicados.
- Isola falhas por ativo, estratégia e adaptador; um ativo defeituoso não invalida resultados válidos dos demais.
- Produz `OrchestrationReport`, análises por ativo e eventos estruturados por estágio, inclusive falhas e status parcial.
- Faz sinais e backtests por estratégia e consulta RAG/Advisor quando fornecidos.

**Fronteira de segurança:** esta camada é analítica. Ela registra explicitamente `risk_status=NOT_ASSESSED`, `RISK_PRECHECK=NOT_RUN`, `execution=DISABLED` e `financial_orders_sent=False`. Não chama o Risk Gate, não autoriza operações e não acessa abertura de posições ou APIs de corretoras. O teste de integração usa provider sintético, não cotações de mercado ao vivo.

## 3. KNOWLEDGE — procedência e governança documental

A `KnowledgeBase` existente foi estendida de forma aditiva e retrocompatível:

- Hash SHA-256 do conteúdo original por documento.
- Metadados controlados: tipo de fonte, data de publicação, intervalo de validade, trust tier editorial, idioma, tags e campos extras JSON limitados.
- Datas ISO-8601 exigem timezone; intervalos inválidos são rejeitados.
- Deduplicação opcional por hash, com transação `BEGIN IMMEDIATE` para serializar a decisão concorrente.
- Ciclo de vida `CURRENT`, `SUPERSEDED` e `RETRACTED`, com motivo de retirada e substituição.
- Busca padrão considera apenas documentos atuais e temporalmente válidos; inclusão de material fora de validade exige seleção explícita de status.
- Migração aditiva/backfill dos documentos preexistentes e citações RAG com hash e metadados de procedência.
- `ResearchIndexer` aceita os novos metadados ao indexar texto, arquivo ou diretório.

**Limites de confiança:** `trust_tier` é uma classificação declarada pelo catalogador, não verificação independente da autoridade da fonte. A camada não faz pesquisa web, não valida DOI, não confirma autoria e não prova que o conteúdo é verdadeiro. O RAG atual continua extrativo/determinístico; não há embeddings nem LLM nesta etapa.

## 4. STRATEGY LAB — catálogo e experimentos

Novo `investai_quant.StrategyLab`:

- Catálogo persistente de candidatos para famílias built-in allowlisted (`ma_cross`, `rsi_reversion`, `vol_breakout`), sem import dinâmico de classes arbitrárias.
- Validação de parâmetros pela factory da própria estratégia.
- Registro idempotente por hash canônico da família e parâmetros.
- Geração de grades cartesianas com limite explícito de candidatos.
- Validação de séries homogêneas por símbolo/timeframe/classe e ordenação temporal estrita.
- Hash do dataset, hash da configuração e hash do protocolo (walk-forward, custos, caixa inicial e gates de pesquisa).
- Avaliação com o walk-forward existente e persistência transacional dos relatórios, métricas OOS, avisos e status.
- Idempotência concorrente no registro de candidatos e na criação de experimentos.
- Comparação permitida somente entre experimentos do mesmo símbolo, timeframe, dataset e protocolo/custos.
- Gates heurísticos `INSUFFICIENT_EVIDENCE`, `REJECTED_BY_HEURISTIC` e `REVIEW_REQUIRED`.

**Limites estatísticos:** `REVIEW_REQUIRED` não significa estratégia aprovada ou lucrativa. O laboratório não faz nested/purged/embargoed cross-validation, não corrige formalmente múltiplos testes/data snooping, não faz validação independente e não promove candidatos automaticamente. O estado de candidato permanece `RESEARCH_ONLY`; não há ligação com execução ou corretora.

## 5. Testes relevantes

Além da suíte integral:

- Integração DATA → QUANT → BRAIN com dois ativos sintéticos, sinais, backtests, RAG, Advisor e estados explícitos de risco/execução.
- Isolamento de falha de provider por ativo, falha individual de estratégia, RAG e Advisor.
- Contratos de barras: tipo incorreto, símbolo/timeframe divergente, ordenação e duplicidade.
- Migração/backfill da KnowledgeBase, hash, datas, filtros de validade, superseding/retraction e citações com proveniência.
- Deduplicação concorrente e persistência idempotente de candidatos/experimentos.
- Comparação bloqueada entre datasets ou protocolos incompatíveis.
- Verificação AST para impedir import/call de caminhos de execução no ORCHESTRATOR.

## 6. Arquivos e compatibilidade

- Nova pasta `investai_orchestrator/`.
- Novo módulo `investai_quant/lab.py` e exports públicos em `investai_quant/__init__.py`.
- Extensão de `investai_brain/knowledge.py` e metadados/citações, mantendo API anterior.
- Atualização de testes, documentação, changelog, configuração de cobertura e scripts de qualidade.
- Versão do projeto: `0.5.0`.
- O pacote 0.4.0 original foi preservado; o trabalho foi feito em cópia separada.

## 7. Pendências explícitas

1. Integrar limites multidimensionais do RISK transacionalmente à abertura de posições, sem permitir bypass do preflight e sem quebrar o Risk Gate legado.
2. Conectar o ORCHESTRATOR a uma avaliação de risco segura e versionada; até lá, `NOT_ASSESSED` é obrigatório.
3. Adicionar nested/purged/embargoed validation, correção de múltiplos testes e análise de data snooping no Strategy Lab.
4. Melhorar o conhecimento com verificadores externos de fonte, ingestão de pesquisa auditável, embeddings avaliados e proteção específica contra prompt injection quando houver LLM.
5. Executar suíte e testes operacionais no Android/Termux real.
6. Prosseguir com os testes P0 de crash/restart no fechamento simulado e reconciliação do estado legado.

## 8. Segurança e governança

Nenhuma credencial de corretora foi adicionada. Nenhuma ordem real é enviada, preparada ou autorizada. O projeto permanece `SIMULATION` / advisory-only. Não houve push, commit, merge ou alteração remota no GitHub; a branch `main` permanece fora desta entrega.

Esta versão entrega integralmente o escopo de código e testes definido para a etapa 0.5.0, dentro das fronteiras e limitações acima. Isso não declara concluído o roadmap geral do INVEST AI nem comprova rentabilidade, qualidade de dados ao vivo ou compatibilidade nativa com Android.
