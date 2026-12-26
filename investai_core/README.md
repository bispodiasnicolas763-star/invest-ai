# INVEST AI CORE — infraestrutura central

Infraestrutura comum: configuração, contratos de dados, SQLite/WAL, migrações, logs, relógio e health checks.

- `config.py`: configuração SIMULATION-only.
- `storage.py`: conexão SQLite fechada explicitamente, transações, `MigrationRunner` serializado/atômico e backup/restauração por snapshot com verificação de integridade e publicação sem sobrescrita implícita.
- `contracts.py`: `Bar`, `AssetClass`, `Timeframe` com validação estrita.
- `logging.py`, `clock.py`, `monitoring.py`: logs estruturados, relógio injetável e health registry.

## Invariantes

- `AppConfig.load()` rejeita qualquer modo diferente de `SIMULATION`.
- Migrações são serializadas por `BEGIN IMMEDIATE` e aplicadas atomicamente.
- Contratos rejeitam NaN, infinito, booleanos em campos numéricos e timestamps sem fuso.
- Nenhuma chave de corretora é necessária ou incluída.

## Testes

```bash
python -m pytest investai_core/tests -q
```
