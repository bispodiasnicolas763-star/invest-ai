# Roadmap técnico

O roadmap amplia a plataforma por evidência e prioridade de risco. Não significa que todos os itens já estejam implementados.

## P0 — Integridade da base e operação local

- Manter suíte integral e cobertura como bloqueadores obrigatórios de cada consolidação; ampliar cobertura especialmente nos adaptadores externos e nos caminhos de falha.
- Executar em Termux/Android; registrar versão do Python, SQLite, arquitetura e resultados.
- Política operacional de backup fora do dispositivo, retenção, criptografia em repouso e ensaio de restauração após crash (snapshot SQLite local já implementado).
- Testes de crash/restart durante migração, gravação e abertura simulada.
- Teste de stress concorrente e fuzzing de contratos numéricos, CSV, autorizações e serialização.

## P1 — Dados multi-mercado confiáveis

- Provedores adicionais por classe de ativo e testes contratuais versionados.
- Coleta incremental com checkpoint, retry/backoff, rate-limit e deduplicação por origem.
- Calendários/feriados, sessões, timezone e ações corporativas para equities/ETFs.
- Reconciliação entre fontes, detecção de candle ausente/duplicado/outlier e proveniência.
- Streaming (WebSocket) desacoplado do caminho histórico, com buffer/reconnect e persistência idempotente.

## P2 — Quant e pesquisa quantitativa

- Backtest multiativo com caixa compartilhado, exposição concorrente, rebalanceamento e custos por classe.
- Modelos de execução por classe de ativo; spread, profundidade, impacto, borrow, funding e taxas específicas.
- Otimização walk-forward nested, purged/embargoed CV quando aplicável e análise de múltiplos testes.
- Ampliar block bootstrap para comparação de estratégias, regime detection, dependência temporal longa, sensibilidade de parâmetros e estabilidade temporal.
- Atribuição de retorno/risco, benchmark, beta, tracking error, VaR/CVaR com hipóteses explícitas.
- Comparação de estratégias com custos e baselines simples, sem promover estratégia por retorno bruto isolado.

## P3 — Risco de carteira

- Ampliar stress tests por símbolo para cenários históricos/hipotéticos com correlação em crise, gaps, liquidez, fatores e convexidade.
- Limites por ativo, classe, setor, moeda, fator, liquidez e concentração.
- Cenários de liquidez/saída, risco de contraparte e risco de modelo.
- Políticas de sizing limitadas por risco, liquidez, confiança de dados e drawdown.
- Relatórios de risco independentes do módulo de estratégia.

## P4 — Inteligência, evidência e automação segura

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
