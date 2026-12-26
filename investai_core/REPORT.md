> **RELATÓRIO DA IMPLEMENTAÇÃO INICIAL:** conteúdo histórico. Para o estado consolidado, interfaces e limitações atuais, consulte o `README.md` deste pacote, o `CHANGELOG.md` e `docs/ARCHITECTURE_STATUS.md`.

# RELATÓRIO TÉCNICO — INVEST AI CORE

Data: 2026-12-22 · Pacote 1/5 · Versão 0.1.0

## 1. Evidência de testes (executados)

```
$ python -m pytest investai_core/tests -q
54 passed in 0.12s
```

| Arquivo de teste | Testes |
|---|---|
| test_config.py | 9 |
| test_storage.py | 11 |
| test_contracts.py | 15 |
| test_logging_clock_ids.py | 12 |
| test_monitoring.py | 7 |

Cobertura do pacote (medida na suíte completa com `--cov`): módulos
`storage`, `contracts`, `config`, `logging`, `monitoring` todos ≥ 95%.

## 2. Features implementadas (status)

| Feature | Status | Evidência |
|---|---|---|
| `AppConfig.load` com modos | **FUNCIONAL** | test_config: modo REAL → `ConfigError` |
| Limites de risco imutáveis (só `config.settings`) | **FUNCIONAL** | teste prova que env não altera limites |
| `Database` (WAL, FK, rollback) | **FUNCIONAL** | test_storage: commit/rollback/FK |
| `MigrationRunner` (versão+checksum) | **FUNCIONAL** | re-aplicação vazia; checksum alterado → `StorageError` |
| Logs JSON + correlation-id | **FUNCIONAL** | teste valida JSON emitido e restauração do contexto |
| `Bar`/`Timeframe` (contrato validado) | **FUNCIONAL** | 15 casos de violação → `ContractError` |
| `FrozenClock` (anti data-dependência, I7) | **FUNCIONAL** | advance/set com fuso exigido |
| `config_hash` canônico | **FUNCIONAL** | ordenação de chaves não altera o hash |
| `HealthRegistry`/`database_health` | **FUNCIONAL** | check falho capturado sem derrubar o app |
| Credenciais/chaves | **NÃO APLICÁVEL** | módulo não aceita segredos |

## 3. Limitações conhecidas

1. `MigrationRunner` exige migrations **idempotentes** — o SQLite em
   modo legado autocommita DDL; um script parcialmente aplicado e
   interrompido será re-executado (por isso `IF NOT EXISTS` obrigatório).
2. Migrations em paralelo (dois processos) podem competir pela tabela
   `schema_migrations` — o registro é protegido por PK, mas a ordem de
   aplicação não é serializada entre processos (uso único = processo
   único do projeto).
3. O banco legado `memory/invest.db` **não** é tocado por este pacote
   a menos que o chamador aponte `Database()` para ele (e nenhum teste
   o faz).
4. `AppConfig` lê o modo de `config.settings` no import — trocar o
   modo exige alterar a fonte (por design; env só pode escolher entre
   valores permitidos).

## 4. Compatibilidade com outros módulos

- `investai_data`, `investai_quant`, `investai_risk`, `investai_brain`
  importam de `investai_core` (matriz auditada em
  `tests_integration/test_dependency_matrix.py` — **11 testes ok**).
- O legado (`core/`, `simulation/`) **não** importa este pacote — zero
  risco de regressão nos 135 testes legados (todos passando).

## 5. Features não implementadas (para fases futuras)

- Criptografia de arquivos sensíveis do home (não há segredos hoje).
- Migração remota/remota versionada (apenas local).
- Exportação de métricas para Prometheus/OTel (health em memória).
- Lock multi-processo de migrations (ver limitação 2).

## 6. Instalação Termux (validação)

```bash
pkg install python                 # 3.14.x
cd ~/invest-ai
python -m pytest investai_core/tests -v     # esperado: 54 passed
```
