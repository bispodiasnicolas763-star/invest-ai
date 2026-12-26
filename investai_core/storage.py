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
import os
import sqlite3
import uuid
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
            con.execute("PRAGMA busy_timeout = 15000")
            con.execute("PRAGMA foreign_keys = ON")
            # WAL e persistente por arquivo. Em primeira abertura concorrente,
            # SQLite pode retornar SQLITE_BUSY apenas ao trocar o journal mode;
            # isso nao deve impedir a conexao, pois BEGIN/timeout continuam
            # protegendo as transacoes mesmo no journal mode atual.
            try:
                con.execute("PRAGMA journal_mode = WAL")
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() and "busy" not in str(exc).lower():
                    raise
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

    @staticmethod
    def _verified_copy(source: Path, destination: Path,
                       overwrite: bool = False) -> Path:
        """Copia snapshot SQLite consistente e valida antes de publicar."""
        source = Path(source)
        destination = Path(destination)
        if not source.is_file():
            raise StorageError(f"Banco de origem inexistente: {source}")
        if source.resolve() == destination.resolve():
            raise StorageError("Origem e destino do banco devem ser diferentes")
        if destination.exists() and not overwrite:
            raise StorageError(f"Destino ja existe: {destination}")

        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError(
                f"Nao foi possivel criar diretorio de backup: {exc}"
            ) from exc
        temporary = destination.with_name(
            f".{destination.name}.{uuid.uuid4().hex}.tmp"
        )
        source_connection = None
        target_connection = None
        try:
            source_uri = source.resolve().as_uri() + "?mode=ro"
            source_connection = sqlite3.connect(
                source_uri, uri=True, timeout=15
            )
            target_connection = sqlite3.connect(str(temporary), timeout=15)
            source_connection.backup(target_connection)
            target_connection.commit()

            integrity = target_connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()
            if not integrity or integrity[0] != "ok":
                raise StorageError(
                    f"Backup/restore falhou integrity_check: {integrity}"
                )
            foreign_key_errors = target_connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()
            if foreign_key_errors:
                raise StorageError(
                    "Backup/restore contem violacoes de chave estrangeira"
                )
        except StorageError:
            if target_connection is not None:
                target_connection.close()
                target_connection = None
            if source_connection is not None:
                source_connection.close()
                source_connection = None
            temporary.unlink(missing_ok=True)
            raise
        except (sqlite3.Error, OSError, ValueError) as exc:
            if target_connection is not None:
                target_connection.close()
                target_connection = None
            if source_connection is not None:
                source_connection.close()
                source_connection = None
            temporary.unlink(missing_ok=True)
            raise StorageError(
                f"Falha ao copiar banco {source} -> {destination}: {exc}"
            ) from exc
        finally:
            if target_connection is not None:
                target_connection.close()
            if source_connection is not None:
                source_connection.close()

        reservation_fd = None
        reservation_identity = None
        published = False
        try:
            if overwrite:
                # Sobrescrita e sempre explicita e usa substituicao atomica.
                os.replace(temporary, destination)
                published = True
            else:
                # O Android/Termux pode nao expor os.link(). Reserve o nome
                # final com O_CREAT|O_EXCL (arquivo sem permissao de leitura)
                # e depois substitua a reserva pelo snapshot ja completo e
                # validado. Publicadores deste mesmo componente nao conseguem
                # reivindicar o destino durante a janela de publicacao.
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
                if hasattr(os, "O_BINARY"):
                    flags |= os.O_BINARY
                reservation_fd = os.open(str(destination), flags, 0o000)
                reserved = os.fstat(reservation_fd)
                reservation_identity = (reserved.st_dev, reserved.st_ino)

                # Confirma que o nome ainda aponta para a reserva que criamos.
                current = destination.lstat()
                if (current.st_dev, current.st_ino) != reservation_identity:
                    raise StorageError(
                        f"Reserva exclusiva do destino foi alterada: {destination}"
                    )

                # O rename substitui somente a reserva; o snapshot temporario
                # ja foi fechado, validado por integrity_check/FK_check e esta
                # no mesmo diretorio/filesystem do destino.
                os.replace(temporary, destination)
                published = True
        except FileExistsError:
            raise StorageError(f"Destino ja existe: {destination}") from None
        except StorageError:
            raise
        except OSError as exc:
            raise StorageError(
                f"Nao foi possivel publicar copia verificada: {exc}"
            ) from exc
        finally:
            if reservation_fd is not None:
                try:
                    os.close(reservation_fd)
                except OSError:
                    pass
            if not published and reservation_identity is not None:
                # Remove somente a reserva criada por esta chamada; se outro
                # processo substituiu seu inode, preserva o arquivo concorrente.
                try:
                    current = destination.lstat()
                    if (current.st_dev, current.st_ino) == reservation_identity:
                        destination.unlink()
                except FileNotFoundError:
                    pass
                except OSError:
                    # A falha de limpeza nao deve ocultar o erro principal.
                    pass
            temporary.unlink(missing_ok=True)
        return destination

    def backup_to(self, destination, *, overwrite: bool = False) -> Path:
        """Cria backup consistente; o destino nao e sobrescrito por padrao."""
        if not isinstance(overwrite, bool):
            raise StorageError("overwrite deve ser booleano")
        return self._verified_copy(self.path, Path(destination), overwrite)

    def restore_from(self, source, *, overwrite: bool = False) -> Path:
        """Restaura de um snapshot verificado para este caminho de banco."""
        if not isinstance(overwrite, bool):
            raise StorageError("overwrite deve ser booleano")
        return self._verified_copy(Path(source), self.path, overwrite)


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

    @staticmethod
    def _execute_script_in_transaction(connection, sql: str) -> None:
        """Executa statements sem `executescript` (que faria COMMIT implicito).

        sqlite3.complete_statement respeita strings, comentarios e blocos
        BEGIN/END de triggers; assim todas as statements ficam na transacao
        `BEGIN IMMEDIATE` da migracao.
        """
        pending = []
        for character in sql:
            pending.append(character)
            if character == ";":
                statement_text = "".join(pending)
                if sqlite3.complete_statement(statement_text):
                    statement = statement_text.strip()
                    if statement:
                        connection.execute(statement)
                    pending.clear()
        pending_text = "".join(pending)
        if pending_text.strip():
            # Aceita script sem ponto-e-virgula final somente quando ele
            # representa uma unica statement completa apos terminacao.
            candidate = pending_text.strip() + ";"
            if not sqlite3.complete_statement(candidate):
                raise StorageError("SQL de migracao incompleto")
            connection.execute(candidate)

    def migrate(self) -> list:
        """Aplica migrations em uma transacao serializada entre processos.

        O lock de escrita e obtido ANTES da leitura de schema_migrations.
        Isso impede dois processos de aplicarem a mesma versao ao mesmo
        tempo ou observarem uma lista pendente desatualizada.
        """
        files = self._discover()
        applied_now = []
        with self.database.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version TEXT PRIMARY KEY,"
                "applied_at TEXT NOT NULL,"
                "checksum TEXT NOT NULL)"
            )
            existing = {
                row["version"]: row["checksum"]
                for row in con.execute(
                    "SELECT version, checksum FROM schema_migrations"
                ).fetchall()
            }

            for path in files:
                version = path.stem
                sql = path.read_text(encoding="utf-8")
                checksum = self._checksum(sql)
                if version in existing:
                    if existing[version] != checksum:
                        raise StorageError(
                            f"Migracao {version} foi alterada apos aplicacao "
                            f"(banco {self.database.path}). Corromper historico "
                            "nao e permitido; crie uma nova migracao."
                        )
                    continue

                self._execute_script_in_transaction(con, sql)
                con.execute(
                    "INSERT INTO schema_migrations "
                    "(version, applied_at, checksum) VALUES (?, ?, ?)",
                    (
                        version,
                        datetime.now(timezone.utc).isoformat(),
                        checksum,
                    ),
                )
                applied_now.append(version)
        return applied_now
