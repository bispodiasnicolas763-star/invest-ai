# INVEST AI — visão consolidada da entrega atual

- Arquitetura: `investai_core`, `investai_data`, `investai_quant`, `investai_risk`, `investai_brain`, `investai_orchestrator` e `investai_observability`, além do núcleo `core/`, `simulation/`, `markets/`.
- Estado operacional: `SIMULATION` / advisory-only; nenhuma negociação real habilitada.
- Release local: 0.8.0, derivada da 0.7.0 preservada (bases 0.5.0, 0.6.0 e 0.7.0 preservadas separadamente).
- Novidades 0.8.0: trilha de eventos e metricas append-only, alertas persistentes, monitores DATA/RISK/MODEL, autodiagnostico e telemetria opcional no ORCHESTRATOR.
- Novidades anteriores: enforcement opcional e transacional de limites multidimensionais no `SimulationEngine`, política de risco persistida por conta, auditoria somente-leitura e crash recovery de fechamento; Strategy Lab com purge/embargo, nested walk-forward e comparação bootstrap + Holm.
- Fronteiras: ORCHESTRATOR solicita avaliação consultiva RISK por contrato versionado, mas não autoriza; a avaliação final continua no `SimulationEngine`; política exige migração explícita para alteração; estatística ainda exploratória; Termux/Android nativo continua pendente.
- Validação Linux: 827 testes, 1.115 subtestes, 90,4% de cobertura combinada e compilação aprovada; Termux/Android nativo pendente. Evidências: `TEST_RESULTS.txt`, `RELATORIO_ETAPA_0_8.md`, `RELATORIO_ETAPA_0_7.md`, `docs/ARCHITECTURE_STATUS.md` e `docs/ROADMAP.md`.

A base GitHub `main` não foi modificada; não houve commit, push ou merge nesta entrega.
