"""Auditoria de decisoes de risco com cadeia de hash (tamper-evident).

Cada evento registra: sequencia, timestamp, tipo, payload JSON e o
hash encadeado (sha256 do registro anterior). Alterar qualquer evento
passado quebra a cadeia — `verify_chain()` acusa a posicao exata.

Este e o registro PROPRIO do pacote RISK (complementa, sem tocar em):
- `sim_authorization_usage` do Risk Gate (legado);
- `decisions`/`trades` do core/database.py (financeiro).
Banco proprio: use um arquivo separado (ex.: <home>/risk_audit.db).
"""

import hashlib
import json
from datetime import datetime, timezone

from investai_core.errors import StorageError
from investai_core.storage import Database

GENESIS_HASH = "0" * 64


def _table_safe(name: str) -> bool:
    """So letras, digitos e underscore (bloqueia injecao de SQL)."""
    return bool(name) and all(c.isalnum() or c == "_" for c in name)


def _canonical(payload) -> str:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"),
        ensure_ascii=True, default=str,
    )


def compute_hash(seq: int, ts: str, kind: str, payload_json: str,
                 prev_hash: str) -> str:
    message = f"{seq}|{ts}|{kind}|{payload_json}|{prev_hash}"
    return hashlib.sha256(message.encode("utf-8")).hexdigest()


class RiskAuditLog:
    """Log append-only de eventos de risco com verificacao de cadeia."""

    def __init__(self, database: Database,
                 table: str = "risk_audit_events"):
        if not _table_safe(table):
            raise StorageError(f"Nome de tabela invalido: {table!r}")
        self.db = database
        self.table = table
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.connect() as con:
            con.execute(
                f"CREATE TABLE IF NOT EXISTS {self.table} ("
                "seq INTEGER NOT NULL UNIQUE,"
                "ts TEXT NOT NULL,"
                "correlation_id TEXT,"
                "kind TEXT NOT NULL,"
                "payload TEXT NOT NULL,"
                "prev_hash TEXT NOT NULL,"
                "hash TEXT NOT NULL)"
            )

    def record(self, kind: str, payload,
               correlation_id: str | None = None) -> dict:
        """Registra um evento; leitura+insericao na mesma transacao."""
        if not kind or not isinstance(kind, str):
            raise ValueError("kind do evento invalido")
        payload_json = _canonical(payload)

        with self.db.connect() as con:
            # BEGIN implicito do DML cobre SELECT + INSERT (atomico)
            row = con.execute(
                f"SELECT seq, hash FROM {self.table} "
                "ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            seq = (row["seq"] + 1) if row else 1
            prev_hash = row["hash"] if row else GENESIS_HASH
            ts = datetime.now(timezone.utc).isoformat()
            event_hash = compute_hash(
                seq, ts, kind, payload_json, prev_hash
            )
            try:
                con.execute(
                    f"INSERT INTO {self.table} "
                    "(seq, ts, correlation_id, kind, payload, "
                    " prev_hash, hash) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (seq, ts, correlation_id, kind, payload_json,
                     prev_hash, event_hash),
                )
            except Exception as exc:
                raise StorageError(
                    f"Falha ao gravar auditoria (seq={seq}): {exc}"
                ) from exc

        return {
            "seq": seq,
            "ts": ts,
            "kind": kind,
            "payload": payload,
            "prev_hash": prev_hash,
            "hash": event_hash,
        }

    def entries(self, kind: str | None = None, limit: int | None = None
                ) -> list:
        sql = f"SELECT * FROM {self.table}"
        params: list = []
        if kind is not None:
            sql += " WHERE kind = ?"
            params.append(kind)
        sql += " ORDER BY seq ASC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self.db.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [
            {
                "seq": row["seq"],
                "ts": row["ts"],
                "correlation_id": row["correlation_id"],
                "kind": row["kind"],
                "payload": json.loads(row["payload"]),
                "prev_hash": row["prev_hash"],
                "hash": row["hash"],
            }
            for row in rows
        ]

    def count(self) -> int:
        with self.db.connect() as con:
            return int(
                con.execute(
                    f"SELECT COUNT(*) FROM {self.table}"
                ).fetchone()[0]
            )

    def verify_chain(self) -> tuple:
        """(ok, problemas[]) — recomputa cada hash da cadeia."""
        with self.db.connect() as con:
            rows = con.execute(
                f"SELECT * FROM {self.table} ORDER BY seq ASC"
            ).fetchall()

        problems = []
        prev_hash = GENESIS_HASH
        expected_seq = 1
        for row in rows:
            if row["seq"] != expected_seq:
                problems.append(
                    f"sequencia quebrada: {row['seq']} != {expected_seq}"
                )
            if row["prev_hash"] != prev_hash:
                problems.append(
                    f"encadeamento quebrado no seq {row['seq']}"
                )
            recomputed = compute_hash(
                row["seq"], row["ts"], row["kind"],
                row["payload"], row["prev_hash"],
            )
            if recomputed != row["hash"]:
                problems.append(
                    f"hash invalido no seq {row['seq']} "
                    "(payload ou registro alterado)"
                )
            prev_hash = row["hash"]
            expected_seq += 1
        return (not problems, problems)
