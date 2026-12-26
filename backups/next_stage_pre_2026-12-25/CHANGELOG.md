# Changelog

## 0.2.0 — continuidade técnica (25/12/2026)

- Endurecimento de validação numérica dos indicadores, métricas e camada consultiva.
- Backtest LONG/SHORT simplificado e sizing direcional, com limites explicitados.
- Melhorias em auditoria concorrente, preflight de risco agregado e migrações SQLite serializadas.
- CSV histórico com classe de ativo/flag adjusted e persistência dessas propriedades.
- Testes negativos para NaN, infinito, booleanos, inteiros extremos, schema antigo, concorrência, stops e estouros de execução simulada.
- Stress testing de carteira LONG/SHORT com choques por símbolo e relatório de perda/comprometimento de capital.
- Block bootstrap histórico com seed reproduzível, amostragem em blocos, VaR/CVaR empíricos e distribuição de drawdown.
- Scripts padronizados de qualidade, configuração pytest/coverage e workflow CI 3.11–3.14.
- Documentação de segurança, arquitetura, roadmap e validação no Termux.

Esta versão não habilita negociação real nem declara validação no Termux.
