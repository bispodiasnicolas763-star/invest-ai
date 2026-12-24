# INVEST AI CORE — infraestrutura central

Pacote 1 de 5 da arquitetura modular do INVEST AI.

## O que é

Camada de infraestrutura compartilhada pelos demais pacotes:

| Módulo | Responsabilidade |
|---|---|
| `config.py` | `AppConfig` — ambientes, home, log level; limites de risco vem só de `config.settings` |
| `storage.py` | `Database` (SQLite/WAL) + `MigrationRunner` (versão + checksum) |
| `logging.py` | Logs JSON estruturados com correlation-id |
| `clock.py` | `SystemClock`/`FrozenClock` — tempo injetável (testes sem data-dependência) |
| `contracts.py` | `Bar`, `AssetClass`, `Timeframe` — contrato de dados entre módulos |
| `errors.py` | Hierarquia `InvestCoreError` (`ConfigError`, `StorageError`, `ContractError`…) |
| `ids.py` | `new_id()` e `config_hash()` (reprodutibilidade, I7) |
| `monitoring.py` | `HealthRegistry` + `database_health` |
| `migrations/0001_init.sql` | Migração base (idempotente) |

## Instalação

**Dependências: NENHUMA externa** (somente stdlib do Python).

```bash
# Termux (Android)
pkg install python            # Python 3.14.x oficial do Termux
cd ~/invest-ai
python -m pytest investai_core/tests -v
```

Desktop/venv:

```bash
python -m venv .venv && source .venv/bin/activate
pip install pytest             # apenas para rodar os testes
python -m pytest investai_core/tests -v
```

## Interfaces de integração

```python
from investai_core import (
    AppConfig, Database, MigrationRunner,          # config/storage
    setup_logging, get_logger, correlation,        # logs
    SystemClock, FrozenClock,                      # tempo
    Bar, AssetClass, Timeframe, timeframe_ms,      # contratos
    new_id, config_hash, HealthRegistry,           # utilitarios
    ConfigError, StorageError, ContractError,      # erros
)

cfg = AppConfig.load()                 # NUNCA aceita modo REAL
db = Database(cfg.resolve("core.db"))
MigrationRunner(db).migrate()           # explicito, idempotente
```

## Segurança

- `AppConfig.load()` com `INVEST_AI_MODE` diferente de `SIMULATION` → `ConfigError` (execução real permanentemente desativada).
- Limites de risco **não** podem ser alterados por variável de ambiente.
- Nenhuma credencial/chave suportada.

## Testes

```bash
python -m pytest investai_core/tests -v     # 54 testes
```
