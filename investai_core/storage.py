"""Armazenamento SQLite e migrations versionadas.

Convencoes:
- Banco de ARQUIVO (Path), nunca `:memory:` por padrao; cada modulo usa
  seu proprio arquivo sob INVEST_AI_HOME (isolamento entre contas).
- Migrations sao arquivos `<versao>.sql` em investai_core/migrations e
  devem ser IDEMPOTENTES (CREATE ... IF NOT EXISTS). O checksum de cada
  migracao aplicada e registrado; alterar um arquivo ja aplicado levanta
  StorageError (protege o banco existente da fase de testes).
- Nenhuma migracao roda automaticamente: chamada explicita de migrate().

Este modulo NUNCA toca no banco legado `memory/invest.db` salvo se o
chamador apontar Database() para esse caminho explicitamente.
"""

import hashlib
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from investai_core.errors import StorageError

DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


class Database:
    """Handle de banco SQLite por arquivo, com transacoes explicitas."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self):
        """Abre uma conexao (PRAGMAs de seguranca) e fecha ao final.

        Uso:
            with db.connect() as con:
                con.execute(...)
        O bloco com `with db:` confirma; excecoes causam rollback.
        """
        try:
            con = sqlite3.connect(str(self.path), timeout=15)
        except sqlite3.Error as exc:
            raise StorageError(
                f"Falha ao abrir banco {self.path}: {exc}"
            ) from exc

        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA foreign_keys = ON")
            con.execute("PRAGMA journal_mode = WAL")
            with con:
                yield con
        except sqlite3.Error as exc:
            raise StorageError(
                f"Erro de banco em {self.path}: {exc}"
            ) from exc
        finally:
            con.close()

    def executescript(self, sql: str) -> None:
        with self.connect() as con:
            con.executescript(sql)


class MigrationRunner:
    """Aplica migrations .sql com registro de versao e checksum."""

    def __init__(self, database: Database, migrations_dir=None):
        self.database = database
        self.migrations_dir = Path(migrations_dir or DEFAULT_MIGRATIONS_DIR)

    def _ensure_table(self) -> None:
        with self.database.connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version TEXT PRIMARY KEY,"
                "applied_at TEXT NOT NULL,"
                "checksum TEXT NOT NULL)"
            )

    @staticmethod
    def _checksum(sql: str) -> str:
        return hashlib.sha256(sql.encode("utf-8")).hexdigest()

    def _discover(self):
        if not self.migrations_dir.is_dir():
            raise StorageError(
                f"Diretorio de migracoes nao encontrado: {self.migrations_dir}"
            )
        files = sorted(self.migrations_dir.glob("*.sql"))
        if not files:
            raise StorageError(
                f"Nenhuma migracao .sql em {self.migrations_dir}"
            )
        return files

    def pending(self):
        """Lista [(Path, version, checksum)] das migracoes pendentes."""
        self._ensure_table()
        with self.database.connect() as con:
            rows = con.execute(
                "SELECT version, checksum FROM schema_migrations"
            ).fetchall()
        applied = {row["version"]: row["checksum"] for row in rows}

        result = []
        for path in self._discover():
            sql = path.read_text(encoding="utf-8")
            version = path.stem
            checksum = self._checksum(sql)
            if version in applied:
                if applied[version] != checksum:
                    raise StorageError(
                        f"Migracao {version} foi alterada apos aplicacao "
                        f"(banco {self.database.path}). Corromper historico "
                        "nao e permitido; crie uma nova migracao."
                    )
                continue
            result.append((path, version, checksum))
        return result

    def migrate(self) -> list:
        """Aplica migracoes pendentes; retorna as versoes aplicadas."""
        applied = []
        for path, version, checksum in self.pending():
            sql = path.read_text(encoding="utf-8")
            with self.database.connect() as con:
                con.executescript(sql)
                con.execute(
                    "INSERT INTO schema_migrations "
                    "(version, applied_at, checksum) VALUES (?, ?, ?)",
                    (
                        version,
                        datetime.now(timezone.utc).isoformat(),
                        checksum,
                    ),
                )
            applied.append(version)
        return applied
