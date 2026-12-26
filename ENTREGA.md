# Entrega consolidada — INVEST AI 0.8.0

**Data:** 25/12/2026 | **Estado:** SIMULATION / advisory-only.

## Escopo

Incremento sobre a base 0.7.0, preservada separadamente. A release adiciona a camada modular de observabilidade e autodiagnóstico.

## Recursos entregues

- `investai_observability` com banco SQLite dedicado e schema versionado.
- Eventos append-only SHA-256, validação de cadeia, IDs idempotentes, triggers de proteção e concorrência serializada.
- Métricas numéricas append-only com validação de finitude, labels limitados, IDs idempotentes e consulta temporal.
- Alertas persistentes OPEN/ACKNOWLEDGED/RESOLVED, deduplicação, ocorrências e transições auditadas. UNKNOWN não resolve alertas anteriores.
- Data Monitor: frescor, sequência OHLCV, gaps configuráveis, rejeições, timestamps futuros e outliers candidatos.
- Risk Monitor: bloqueios, NOT_ASSESSED, hash de política, frescor de snapshot e violações da fronteira de autoridade.
- Model Monitor: degradação de MAE/acurácia direcional e PSI de features.
- SelfDiagnostic: integridade SQLite, foreign keys, cadeia de auditoria e health checks extensíveis.
- MonitoringRuntime síncrono sem tarefas de fundo.
- Integração opcional de eventos do ORCHESTRATOR; falhas de telemetria são expostas sem interromper análise.

## Segurança e limites

- Sem APIs de execução, alteração de risco, mutação de posições, remoção de candles ou promoção automática de modelos.
- Banco de observabilidade deve ser separado dos bancos financeiros/simulados.
- Hash-chain detecta adulteração; não é âncora externa assinada contra reescrita completa por quem controla o arquivo.
- Sem scheduler, notificações externas, dashboard, exporters, retenção automática ou validação Termux/Android nesta sessão.

## Validação reproduzida

- 827 testes e 1.115 subtestes aprovados.
- 90,4% de cobertura combinada dos sete pacotes modulares.
- `compileall` aprovado e nenhuma `ResourceWarning` observada na execução final de cobertura.
- Patch aplicado sobre cópia limpa da 0.7.0: 244/244 hashes e 827/1.115 testes aprovados.
- ZIP: `unzip -t` aprovado; extração limpa: 244/244 hashes e 827/1.115 testes aprovados.
- O validador local concluiu em Linux x86_64; `PREFIX` não foi detectado, portanto não é uma validação nativa do Termux/Android.

Consultar `TEST_RESULTS.txt`, `RELATORIO_ETAPA_0_8.md`, `MANIFEST.sha256` e `PATCH_0_8_0.diff` para as evidências e limites completos.
