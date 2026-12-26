# Roadmap técnico

## 0.8.0 — Observabilidade, alertas e autodiagnóstico

- [x] `investai_observability` com banco SQLite isolado e schema versionado.
- [x] Trilha de eventos append-only com SHA-256, idempotência, verificação de cadeia e serialização concorrente.
- [x] Métricas append-only com validação numérica, limites de labels e consulta temporal.
- [x] Alertas persistentes com deduplicação, reconhecimento, resolução e transições auditadas.
- [x] DATA monitor: frescor, integridade temporal OHLCV, gaps configuráveis, rejeição e outliers candidatos.
- [x] RISK monitor: NOT_ASSESSED, BLOCKED, hash, idade de snapshot e fronteira de autoridade.
- [x] MODEL monitor: MAE/acurácia direcional e PSI de features, com UNKNOWN para amostras insuficientes.
- [x] Self-Diagnostic com checks do SQLite, foreign keys e cadeia de eventos; checks customizados não podem substituir built-ins.
- [x] Runtime síncrono, sem workers/threads/scheduler implícitos; ORCHESTRATOR publica eventos via adapter opcional.
- [ ] Scheduler configurável e recuperação de ciclos perdidos, com comportamento adequado a Android/Termux.
- [ ] Notificações externas com retry, rate limit, assinatura e consentimento; sem autoridade operacional.
- [ ] Dashboard/CLI operacional, exporter Prometheus/OpenTelemetry e consulta histórica agregada.
- [ ] Retenção/arquivamento de métricas e eventos com ancoragem externa de hash e política de backup criptografado.
- [ ] Validação e ensaio de restauração nativos no Termux/Android.


O roadmap amplia a plataforma por evidência e prioridade de risco. Os itens marcados `[x]` foram implementados e testados na versão local indicada; não significam certificação de mercado ou validação operacional no Android.

## P0 — Integridade da base e operação local

- [x] Backup SQLite portavel sem `os.link`: reserva exclusiva `O_EXCL`, publicacao do snapshot verificado e testes de corrida/limpeza; HTTPError fecha resposta subjacente. Validado em Linux; repetir no Termux.
- Manter suíte integral e cobertura como bloqueadores obrigatórios de cada consolidação; ampliar cobertura especialmente nos adaptadores externos e nos caminhos de falha.
- [ ] Executar em Termux/Android; registrar versão do Python, SQLite, arquitetura e resultados no dispositivo de destino.
- Política operacional de backup fora do dispositivo, retenção, criptografia em repouso e ensaio periódico de restauração.
- [x] Testes de crash/restart durante migração SQLite e ingestão DATA (rollback atômico verificado).
- [x] Teste de crash/restart durante abertura simulada após insert da posição: nonce, caixa, posição e evento revertem juntos.
- [x] Testes de crash/restart durante fechamento simulado, após atualização do caixa e após alteração de status da posição; rollback integral verificado.
- [x] `SimulationEngine.audit_state()` somente-leitura para integridade SQLite, foreign keys, reconciliação de caixa, reserva de posições, eventos e uso de autorizações.
- [x] Fuzz determinístico inicial de 750 linhas OHLCV com tipos/valores adversariais.
- [ ] Ampliar fuzzing para CSV, autorizações HMAC, serialização e stress concorrente prolongado.

## P1 — Dados multi-mercado confiáveis

- Provedores adicionais por classe de ativo e testes contratuais versionados.
- [x] Coleta incremental com checkpoint atômico, retry/backoff, rate-limit por instância e UPSERT idempotente em janela sobreposta.
- [ ] Cursor histórico por provider, paginação `start_time`, rate-limit distribuído e reconciliação de checkpoints.
- Calendários/feriados, sessões, timezone e ações corporativas para equities/ETFs.
- Reconciliação entre fontes, detecção de candle ausente/duplicado/outlier e proveniência.
- Streaming (WebSocket) desacoplado do caminho histórico, com buffer/reconnect e persistência idempotente.

## P2 — Quant e pesquisa quantitativa

- [x] Strategy Lab com candidatos built-in allowlisted, validação de parâmetros, grades limitadas, walk-forward persistido e hashes de dataset/configuração/protocolo.
- [x] Walk-forward com `purge_bars` e `embargo_bars`, mantendo janelas OOS cronológicas e não sobrepostas.
- [x] Nested walk-forward: seleção interna no treino externo e avaliação no teste externo intocado; nenhum candidato é promovido automaticamente.
- [x] Comparação exploratória com circular block bootstrap e correção de Holm; coorte exige dataset/protocolo/símbolo/timeframe/janelas compatíveis e amostra mínima.
- [ ] White SPA/Reality Check, Probability of Backtest Overfitting, controles adicionais de data snooping e validação cross-market/regime independente.
- [x] Backtest multiativo experimental com caixa compartilhado, exposição concorrente, limites por posição, teto de exposição bruta agregada, SHORT 1:1 e custos uniformes.
- [ ] Rebalanceamento por pesos-alvo, custos por classe/venue, conversão FX, funding/borrow e calendário de sessão.
- Modelos de execução por classe de ativo; spread, profundidade, impacto, borrow, funding e taxas específicas.
- Atribuição de retorno/risco, benchmark, beta, tracking error, VaR/CVaR com hipóteses explícitas.
- Comparação de estratégias com custos e baselines simples, sem promover estratégia por retorno bruto isolado.

## P3 — Risco de carteira

- Ampliar stress tests por símbolo para cenários históricos/hipotéticos com correlação em crise, gaps, liquidez, fatores e convexidade.
- [x] Limites por classe de ativo, setor, moeda e fator com metadados explícitos e falha fechada.
- [x] Enforcement multidimensional opcional dentro da transação `BEGIN IMMEDIATE` de abertura do `SimulationEngine`, preservando o Risk Gate HMAC legado.
- [x] Persistência por conta da política e metadados com SHA-256; restauração no reinício e bloqueio de divergência de configuração.
- [ ] Ferramenta explícita e auditada de migração/versionamento de política de risco.
- [ ] Limites por liquidez, concentração cross-account e risco de contraparte.
- Cenários de liquidez/saída, risco de contraparte e risco de modelo.
- Políticas de sizing limitadas por risco, liquidez, confiança de dados e drawdown.
- Relatórios de risco independentes do módulo de estratégia.

## P4 — Inteligência, evidência e automação segura

- [x] Contrato tipado/versionado ORCHESTRATOR↔RISK, snapshot consistente e avaliação consultiva com hash/conta/frescor; `NOT_ASSESSED` em falhas e sem substituir a barreira transacional do SimulationEngine.
- Provider de LLM plugável e opcional, com citação obrigatória, controle de prompt injection e sem acesso a execução.
- Embeddings locais/opcionais com avaliação de recuperação e fallback determinístico.
- Pesquisa automatizada de papers/datasets, versionamento de hipóteses e reprodução de resultados.
- Avaliação calibrada de confiança, drift, atribuição e monitoramento de qualidade do sinal.
- Agendamento e alertas consultivos; qualquer ação externa permanece bloqueada até revisão de segurança específica.

## P5 — Integrações externas (somente sandbox em primeiro lugar)

- Adaptador de paper trading isolado e desligado por padrão.
- Gestão de chaves com armazenamento seguro do sistema operacional, nunca arquivos de texto.
- Reconciliação de ordens/execuções e idempotência, inicialmente sem permissão de envio real.
- Revisão independente, kill switch, limites imutáveis e aprovação humana antes de qualquer eventual escopo real.

## Critério para declarar um marco concluído

Código + testes determinísticos + testes negativos + documentação + reprodução do ambiente alvo. Para integrações externas, exige testes contratuais e evidência do serviço real/sandbox. Uma contagem de testes isolada não é critério suficiente.
