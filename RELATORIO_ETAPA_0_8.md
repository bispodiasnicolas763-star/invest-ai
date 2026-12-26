# Relatório técnico — INVEST AI 0.8.0

**Release:** 0.8.0, derivada da base 0.7.0 preservada separadamente.  
**Data do marco:** 25/12/2026.  
**Modo operacional:** `SIMULATION / advisory-only`.  
**Estado:** implementação e validação local concluídas; validação nativa Termux/Android pendente.

## 1. Escopo implementado

- Novo pacote `investai_observability`, com banco SQLite dedicado e schema versionado.
- `ObservabilityStore`: eventos append-only com sequência serializada, payload JSON canônico, SHA-256 encadeado, idempotência, verificação de integridade e triggers contra UPDATE/DELETE acidentais.
- Métricas append-only com validação de valores finitos, IDs idempotentes, limites de labels e consulta temporal.
- Alertas persistentes `OPEN / ACKNOWLEDGED / RESOLVED`, deduplicação, contagem de ocorrências e transições auditadas.
- `DataMonitor`: frescor, candles vazios/malformados, símbolo/timeframe, ordenação, duplicatas, gaps opcionais, timestamp futuro, rejeição do provider e outliers candidatos de preço/volume.
- `RiskMonitor`: `ASSESSED`, `BLOCKED`, `PARTIAL`, `NOT_ASSESSED`, estados inesperados, hash de política, idade de snapshot e fronteira de autoridade. Entrada não iterável é `CRITICAL`; amostra genuinamente vazia é `UNKNOWN`.
- `ModelMonitor`: degradação de MAE/acurácia direcional e Population Stability Index (PSI) de features; amostras insuficientes retornam `UNKNOWN`.
- `SelfDiagnostic`: quick check, foreign keys, saúde das tabelas, cadeia de eventos e checks adicionais isolados, sem autorreparo.
- `MonitoringRuntime`: coordenação síncrona, sem threads, timers ou scheduler implícitos.
- Integração opcional com `AnalysisOrchestrator`; erro de telemetria é exposto em `telemetry_errors` e não interrompe o pipeline analítico.
- Testes para validação adversarial, serialização concorrente, idempotência, adulteração, ciclos de alerta, falhas de backend e recuperação após encerramento abrupto de processo.

## 2. Decisões e fronteiras de segurança

- A observabilidade não possui APIs para abrir/fechar posições, executar ordens, alterar políticas de risco, remover candles ou promover modelos.
- O banco de observabilidade deve permanecer separado dos bancos do `SimulationEngine`, RISK e legado.
- `UNKNOWN` não resolve alertas anteriores: falta de evidência não é evidência de recuperação.
- O `ORCHESTRATOR` só recebe um adapter opcional `record_event`; uma falha na telemetria não concede nem retira autoridade financeira.
- O sistema continua sem credenciais de corretora e sem execução financeira real.
- A cadeia SHA-256 e os triggers são tamper-evident contra alterações acidentais ou parciais. Não são assinatura externa nem imutabilidade contra alguém que controle integralmente o arquivo SQLite e consiga reescrever toda a cadeia. Ancoragem externa continua necessária para garantias mais fortes.

## 3. Validação reproduzida

| Verificação | Resultado |
|---|---:|
| Python | 3.13.5 |
| pytest | 9.0.2 |
| SQLite | 3.46.1 |
| Plataforma observada | Linux x86_64 / glibc 2.41 |
| `compileall` | aprovado |
| Suíte integral | **827 testes aprovados** |
| Subtestes | **1.115 aprovados** |
| Cobertura combinada dos sete pacotes modulares | **90,4%** |
| `ResourceWarning` na execução final de cobertura | nenhum observado |
| Script `termux_validate.sh` | concluído em Linux |
| `PREFIX` do Termux | não detectado |

A execução de `termux_validate.sh` nesta sessão confirma apenas a suíte local Linux. Ela **não** confirma execução no Android, no ambiente Termux ou no telefone de destino.

## 4. Limitações ainda abertas

- Sem scheduler nativo, daemon, recuperação automática de ciclos perdidos ou workers de fundo.
- Sem notificações push, e-mail, webhook, dashboard, CLI operacional dedicada ou exporter Prometheus/OpenTelemetry.
- Sem retenção/arquivamento automático; a política de retenção precisa ser definida antes de operação prolongada.
- Sem ancoragem externa da hash-chain e sem cópia de auditoria fora do dispositivo.
- A detecção de gaps pode sinalizar falsos positivos em mercados com sessões, feriados e leilões; calendários por mercado/timeframe ainda faltam.
- PSI, MAE e acurácia direcional são indicadores de monitoramento e triagem; não provam drift causal, significância estatística ou validade preditiva. Devem receber séries OOS cronológicas e janelas comparáveis.
- A conexão nativa Termux/Android, ensaios prolongados e restauração no dispositivo de destino ainda precisam ser executados pelo ambiente Android real.

## 5. Integridade e distribuição

O patch `PATCH_0_8_0.diff` foi aplicado sem conflitos em uma cópia limpa da base 0.7.0; o manifesto dessa cópia confirmou 244/244 arquivos e a suíte nela repetiu 827 testes e 1.115 subtestes aprovados. O ZIP passou em `unzip -t`, foi extraído em diretório limpo, confirmou 244/244 hashes e repetiu a suíte (827 testes / 1.115 subtestes). O manifesto inclui os arquivos versionados do projeto, mas exclui intencionalmente o próprio manifesto e o patch para evitar autorreferência/ciclo de hashes. O patch incremental é destinado a uma cópia limpa da base 0.7.0; não deve ser aplicado sobre uma instalação modificada sem backup.

Nenhuma alteração foi enviada ao GitHub: sem commit, push ou merge. A base 0.7.0 foi preservada.
