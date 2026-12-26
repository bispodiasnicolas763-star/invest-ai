"""Persistencia append-only para eventos, metricas e estado de alertas.

A trilha de eventos e encadeada por SHA-256 e protegida por triggers SQLite
contra UPDATE/DELETE acidentais. A verificacao criptografica continua sendo
necessaria: um administrador do arquivo pode remover triggers ou reescrever
as tabelas; hash-chain e tamper-evident, nao assinatura externa imutavel.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from investai_core.errors import StorageError
from investai_core.storage import Database

GENESIS_HASH = "0" * 64
_COMPONENT_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
_EVENT_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")
_SEVERITIES = {"INFO", "WARNING", "CRITICAL"}
_ALERT_STATUSES = {"OPEN", "ACKNOWLEDGED", "RESOLVED"}


def _canonical(value: Any) -> str:
    try:
        encoded = json.dumps(
            value, sort_keys=True, separators=(",", ":"),
            ensure_ascii=True, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise ValueError("payload deve conter somente JSON finito e aciclico") from exc
    if len(encoded) > 1_000_000:
        raise ValueError("payload excede o limite de 1 MB")
    return encoded.decode("utf-8")


def _timestamp(value: datetime | str | None) -> str:
    if value is None:
        value = datetime.now(timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("timestamp ISO-8601 invalido") from exc
    elif isinstance(value, datetime):
        parsed = value
    else:
        raise ValueError("timestamp deve ser datetime ou ISO-8601")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp deve conter fuso horario")
    return parsed.astimezone(timezone.utc).isoformat()


def _event_hash(seq: int, event_id: str, occurred_at: str, component: str,
                event_type: str, severity: str, correlation_id: str | None,
                payload_json: str, prev_hash: str) -> str:
    canonical = "|".join((
        str(seq), event_id, occurred_at, component, event_type, severity,
        correlation_id or "", payload_json, prev_hash,
    ))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ObservabilityStore:
    """Banco isolado para telemetria; nao usa banco de simulacao/corretora."""

    SCHEMA_VERSION = 1

    def __init__(self, database: Database):
        if not isinstance(database, Database):
            raise TypeError("database deve ser investai_core.storage.Database")
        self.db = database
        self._initialize()

    def _initialize(self) -> None:
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("""CREATE TABLE IF NOT EXISTS obs_metadata (
                key TEXT PRIMARY KEY, value TEXT NOT NULL)""")
            con.execute("""CREATE TABLE IF NOT EXISTS obs_events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                occurred_at TEXT NOT NULL,
                component TEXT NOT NULL,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL CHECK(severity IN ('INFO','WARNING','CRITICAL')),
                correlation_id TEXT,
                payload TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                event_hash TEXT NOT NULL UNIQUE)""")
            con.execute("CREATE INDEX IF NOT EXISTS idx_obs_events_component_time ON obs_events(component, occurred_at)")
            con.execute("""CREATE TABLE IF NOT EXISTS obs_metrics (
                metric_id TEXT PRIMARY KEY,
                recorded_at TEXT NOT NULL,
                name TEXT NOT NULL,
                value REAL NOT NULL,
                unit TEXT,
                source TEXT NOT NULL,
                labels TEXT NOT NULL)""")
            con.execute("CREATE INDEX IF NOT EXISTS idx_obs_metrics_name_time ON obs_metrics(name, recorded_at)")
            con.execute("""CREATE TRIGGER IF NOT EXISTS trg_obs_metrics_no_update
                BEFORE UPDATE ON obs_metrics BEGIN
                SELECT RAISE(ABORT, 'obs_metrics is append-only'); END""")
            con.execute("""CREATE TRIGGER IF NOT EXISTS trg_obs_metrics_no_delete
                BEFORE DELETE ON obs_metrics BEGIN
                SELECT RAISE(ABORT, 'obs_metrics is append-only'); END""")
            con.execute("""CREATE TABLE IF NOT EXISTS obs_alerts (
                alert_key TEXT PRIMARY KEY,
                component TEXT NOT NULL,
                code TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('OPEN','ACKNOWLEDGED','RESOLVED')),
                severity TEXT NOT NULL CHECK(severity IN ('INFO','WARNING','CRITICAL')),
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                resolved_at TEXT,
                occurrences INTEGER NOT NULL CHECK(occurrences >= 1),
                details TEXT NOT NULL,
                acknowledged_by TEXT)""")
            con.execute("CREATE INDEX IF NOT EXISTS idx_obs_alerts_status_severity ON obs_alerts(status, severity)")
            con.execute("""CREATE TRIGGER IF NOT EXISTS trg_obs_events_no_update
                BEFORE UPDATE ON obs_events BEGIN
                SELECT RAISE(ABORT, 'obs_events is append-only'); END""")
            con.execute("""CREATE TRIGGER IF NOT EXISTS trg_obs_events_no_delete
                BEFORE DELETE ON obs_events BEGIN
                SELECT RAISE(ABORT, 'obs_events is append-only'); END""")
            row = con.execute(
                "SELECT value FROM obs_metadata WHERE key='schema_version'"
            ).fetchone()
            if row is None:
                con.execute(
                    "INSERT INTO obs_metadata(key,value) VALUES('schema_version',?)",
                    (str(self.SCHEMA_VERSION),),
                )
            elif row["value"] != str(self.SCHEMA_VERSION):
                raise StorageError(
                    f"Schema observability incompatível: {row['value']} != {self.SCHEMA_VERSION}"
                )

    @staticmethod
    def _append_event_tx(con, *, component: str, event_type: str,
                         severity: str, payload: dict,
                         correlation_id: str | None,
                         occurred_at: str, event_id: str | None = None) -> dict:
        event_id = event_id or uuid.uuid4().hex
        existing = con.execute(
            "SELECT * FROM obs_events WHERE event_id=?", (event_id,)
        ).fetchone()
        payload_json = _canonical(payload)
        if existing is not None:
            expected = (
                existing["component"] == component
                and existing["event_type"] == event_type
                and existing["severity"] == severity
                and existing["correlation_id"] == correlation_id
                and existing["payload"] == payload_json
            )
            if not expected:
                raise ValueError("event_id reutilizado com conteudo divergente")
            return ObservabilityStore._event_dict(existing, duplicate=True)
        row = con.execute(
            "SELECT seq,event_hash FROM obs_events ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        seq = int(row["seq"]) + 1 if row else 1
        prev_hash = row["event_hash"] if row else GENESIS_HASH
        digest = _event_hash(
            seq, event_id, occurred_at, component, event_type, severity,
            correlation_id, payload_json, prev_hash,
        )
        con.execute("""INSERT INTO obs_events(
            seq,event_id,occurred_at,component,event_type,severity,
            correlation_id,payload,prev_hash,event_hash
            ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (seq,event_id,occurred_at,component,event_type,severity,
             correlation_id,payload_json,prev_hash,digest),
        )
        return {
            "seq": seq, "event_id": event_id, "occurred_at": occurred_at,
            "component": component, "event_type": event_type,
            "severity": severity, "correlation_id": correlation_id,
            "payload": payload, "prev_hash": prev_hash,
            "event_hash": digest, "duplicate": False,
        }

    @staticmethod
    def _event_dict(row, *, duplicate: bool = False) -> dict:
        return {
            "seq": row["seq"], "event_id": row["event_id"],
            "occurred_at": row["occurred_at"], "component": row["component"],
            "event_type": row["event_type"], "severity": row["severity"],
            "correlation_id": row["correlation_id"],
            "payload": json.loads(row["payload"]),
            "prev_hash": row["prev_hash"], "event_hash": row["event_hash"],
            "duplicate": duplicate,
        }

    def record_event(self, component: str, event_type: str, *,
                     severity: str = "INFO", payload: dict | None = None,
                     correlation_id: str | None = None,
                     occurred_at: datetime | str | None = None,
                     event_id: str | None = None) -> dict:
        if not isinstance(component, str) or not _COMPONENT_RE.fullmatch(component):
            raise ValueError("component invalido")
        if not isinstance(event_type, str) or not _EVENT_RE.fullmatch(event_type):
            raise ValueError("event_type invalido")
        if not isinstance(severity, str) or severity not in _SEVERITIES:
            raise ValueError("severity deve ser INFO, WARNING ou CRITICAL")
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            raise ValueError("payload deve ser dict")
        if correlation_id is not None and (
            not isinstance(correlation_id, str) or len(correlation_id) > 128
        ):
            raise ValueError("correlation_id invalido")
        if event_id is not None and (
            not isinstance(event_id, str) or not 1 <= len(event_id) <= 128
        ):
            raise ValueError("event_id invalido")
        timestamp = _timestamp(occurred_at)
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return self._append_event_tx(
                con, component=component, event_type=event_type,
                severity=severity, payload=payload,
                correlation_id=correlation_id, occurred_at=timestamp,
                event_id=event_id,
            )

    def record_metric(self, name: str, value: float, *, unit: str | None = None,
                      source: str, labels: dict | None = None,
                      recorded_at: datetime | str | None = None,
                      metric_id: str | None = None) -> dict:
        if not isinstance(name, str) or not _EVENT_RE.fullmatch(name):
            raise ValueError("nome de metrica invalido")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("valor da metrica deve ser numerico e finito")
        try:
            numeric_value = float(value)
        except (OverflowError, TypeError, ValueError) as exc:
            raise ValueError("valor da metrica deve ser numerico e finito") from exc
        if not math.isfinite(numeric_value):
            raise ValueError("valor da metrica deve ser numerico e finito")
        if not isinstance(source, str) or not _COMPONENT_RE.fullmatch(source):
            raise ValueError("source invalido")
        if unit is not None and (not isinstance(unit, str) or len(unit) > 32):
            raise ValueError("unit invalida")
        if labels is None:
            labels = {}
        if not isinstance(labels, dict) or len(labels) > 20:
            raise ValueError("labels deve ser dict com no maximo 20 chaves")
        if any(not isinstance(k, str) or len(k) > 48 for k in labels):
            raise ValueError("chave de label invalida")
        labels_json = _canonical(labels)
        if len(labels_json) > 4096:
            raise ValueError("labels excedem o limite de 4 KB")
        timestamp = _timestamp(recorded_at)
        if metric_id is not None and (
            not isinstance(metric_id, str) or not 1 <= len(metric_id) <= 128
        ):
            raise ValueError("metric_id invalido")
        metric_id = metric_id or uuid.uuid4().hex
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            existing = con.execute(
                "SELECT * FROM obs_metrics WHERE metric_id=?", (metric_id,)
            ).fetchone()
            if existing:
                same = (
                    existing["name"] == name and existing["value"] == numeric_value
                    and existing["unit"] == unit and existing["source"] == source
                    and existing["labels"] == labels_json
                )
                if not same:
                    raise ValueError("metric_id reutilizado com conteudo divergente")
                return {"metric_id": metric_id, "duplicate": True}
            con.execute("""INSERT INTO obs_metrics(
                metric_id,recorded_at,name,value,unit,source,labels
                ) VALUES(?,?,?,?,?,?,?)""",
                (metric_id,timestamp,name,numeric_value,unit,source,labels_json),
            )
        return {"metric_id": metric_id, "duplicate": False}

    def query_metrics(self, name: str, *, since: datetime | str | None = None,
                      limit: int = 1000) -> list[dict]:
        if not isinstance(name, str) or not name:
            raise ValueError("name obrigatorio")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100_000:
            raise ValueError("limit deve estar entre 1 e 100000")
        sql = "SELECT * FROM obs_metrics WHERE name=?"
        params: list = [name]
        if since is not None:
            sql += " AND recorded_at>=?"
            params.append(_timestamp(since))
        sql += " ORDER BY recorded_at, metric_id LIMIT ?"
        params.append(limit)
        with self.db.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [{
            "metric_id": row["metric_id"], "recorded_at": row["recorded_at"],
            "name": row["name"], "value": row["value"], "unit": row["unit"],
            "source": row["source"], "labels": json.loads(row["labels"]),
        } for row in rows]

    def list_events(self, *, component: str | None = None,
                    limit: int = 1000) -> list[dict]:
        if component is not None and (
            not isinstance(component, str) or not _COMPONENT_RE.fullmatch(component)
        ):
            raise ValueError("component invalido")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100_000:
            raise ValueError("limit deve estar entre 1 e 100000")
        sql = "SELECT * FROM obs_events"
        params: list = []
        if component is not None:
            sql += " WHERE component=?"
            params.append(component)
        sql += " ORDER BY seq DESC LIMIT ?"
        params.append(limit)
        with self.db.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._event_dict(row) for row in reversed(rows)]

    def verify_event_chain(self) -> tuple[bool, list[str]]:
        with self.db.connect() as con:
            rows = con.execute("SELECT * FROM obs_events ORDER BY seq ASC").fetchall()
        problems = []
        previous = GENESIS_HASH
        expected_seq = 1
        for row in rows:
            if row["seq"] != expected_seq:
                problems.append(f"sequencia quebrada: {row['seq']} != {expected_seq}")
            if row["prev_hash"] != previous:
                problems.append(f"encadeamento quebrado no evento {row['seq']}")
            try:
                parsed = json.loads(row["payload"])
                if _canonical(parsed) != row["payload"]:
                    problems.append(f"payload nao canonico no evento {row['seq']}")
            except (json.JSONDecodeError, ValueError):
                problems.append(f"payload invalido no evento {row['seq']}")
            recomputed = _event_hash(
                row["seq"], row["event_id"], row["occurred_at"],
                row["component"], row["event_type"], row["severity"],
                row["correlation_id"], row["payload"], row["prev_hash"],
            )
            if recomputed != row["event_hash"]:
                problems.append(f"hash invalido no evento {row['seq']}")
            previous = row["event_hash"]
            expected_seq += 1
        return not problems, problems

    def health_check(self) -> dict:
        with self.db.connect() as con:
            quick = con.execute("PRAGMA quick_check").fetchone()
            foreign = con.execute("PRAGMA foreign_key_check").fetchall()
            event_count = int(con.execute("SELECT COUNT(*) FROM obs_events").fetchone()[0])
            metric_count = int(con.execute("SELECT COUNT(*) FROM obs_metrics").fetchone()[0])
            open_alerts = int(con.execute(
                "SELECT COUNT(*) FROM obs_alerts WHERE status IN ('OPEN','ACKNOWLEDGED')"
            ).fetchone()[0])
        chain_ok, chain_problems = self.verify_event_chain()
        db_ok = bool(quick and str(quick[0]).lower() == "ok" and not foreign)
        return {
            "ok": db_ok and chain_ok,
            "database_ok": db_ok,
            "chain_ok": chain_ok,
            "chain_problems": chain_problems,
            "event_count": event_count,
            "metric_count": metric_count,
            "open_alerts": open_alerts,
        }

    def _active_alerts(self, component: str) -> list[dict]:
        with self.db.connect() as con:
            rows = con.execute("""SELECT * FROM obs_alerts
                WHERE component=? AND status IN ('OPEN','ACKNOWLEDGED')""",
                (component,),
            ).fetchall()
        return [{**dict(row), "details": json.loads(row["details"])} for row in rows]

    def set_alert(self, *, alert_key: str, component: str, code: str,
                  severity: str, title: str, message: str, details: dict,
                  occurred_at: datetime | str | None = None) -> dict:
        if not isinstance(alert_key, str) or not alert_key or len(alert_key) > 200:
            raise ValueError("alert_key invalida")
        if not isinstance(component, str) or not _COMPONENT_RE.fullmatch(component):
            raise ValueError("component invalido")
        if not isinstance(severity, str) or severity not in _SEVERITIES:
            raise ValueError("severity invalida")
        if (not all(isinstance(value, str) and value for value in (code, title, message))
                or len(code) > 100 or len(title) > 250 or len(message) > 2000):
            raise ValueError("code/title/message invalidos ou acima dos limites")
        if not isinstance(details, dict):
            raise ValueError("details deve ser dict")
        timestamp = _timestamp(occurred_at)
        details_json = _canonical(details)
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            previous = con.execute(
                "SELECT * FROM obs_alerts WHERE alert_key=?", (alert_key,)
            ).fetchone()
            if previous and previous["status"] in ("OPEN", "ACKNOWLEDGED"):
                con.execute("""UPDATE obs_alerts SET severity=?,title=?,message=?,
                    last_seen=?,occurrences=occurrences+1,details=?
                    WHERE alert_key=?""",
                    (severity,title,message,timestamp,details_json,alert_key),
                )
                transition = "ALERT_REFRESHED"
            else:
                first_seen = timestamp
                con.execute("""INSERT INTO obs_alerts(
                    alert_key,component,code,status,severity,title,message,
                    first_seen,last_seen,resolved_at,occurrences,details,acknowledged_by
                    ) VALUES(?,?,?,'OPEN',?,?,?,?,?,NULL,1,?,NULL)
                    ON CONFLICT(alert_key) DO UPDATE SET
                    component=excluded.component, code=excluded.code,
                    status='OPEN', severity=excluded.severity,
                    title=excluded.title, message=excluded.message,
                    first_seen=excluded.first_seen,last_seen=excluded.last_seen,
                    resolved_at=NULL,occurrences=1,details=excluded.details,
                    acknowledged_by=NULL""",
                    (alert_key,component,code,severity,title,message,
                     first_seen,timestamp,details_json),
                )
                transition = "ALERT_OPENED"
            event = self._append_event_tx(
                con, component=component, event_type=transition,
                severity=severity,
                payload={"alert_key":alert_key,"code":code,"title":title,
                         "message":message,"details":details},
                correlation_id=alert_key, occurred_at=timestamp,
            )
            row = con.execute(
                "SELECT * FROM obs_alerts WHERE alert_key=?", (alert_key,)
            ).fetchone()
        return {**dict(row), "details": json.loads(row["details"]), "event": event}

    def resolve_alert(self, alert_key: str, *, reason: str = "condition_cleared",
                      occurred_at: datetime | str | None = None) -> bool:
        if not isinstance(alert_key, str) or not 1 <= len(alert_key) <= 200:
            raise ValueError("alert_key invalida")
        if not isinstance(reason, str) or not reason or len(reason) > 500:
            raise ValueError("reason invalido")
        timestamp = _timestamp(occurred_at)
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "SELECT * FROM obs_alerts WHERE alert_key=?", (alert_key,)
            ).fetchone()
            if row is None or row["status"] == "RESOLVED":
                return False
            con.execute("UPDATE obs_alerts SET status='RESOLVED',resolved_at=?,last_seen=? WHERE alert_key=?",
                        (timestamp,timestamp,alert_key))
            self._append_event_tx(
                con, component=row["component"], event_type="ALERT_RESOLVED",
                severity="INFO", payload={"alert_key":alert_key,"reason":reason},
                correlation_id=alert_key, occurred_at=timestamp,
            )
        return True

    def acknowledge_alert(self, alert_key: str, *, actor: str,
                          occurred_at: datetime | str | None = None) -> bool:
        if not isinstance(alert_key, str) or not 1 <= len(alert_key) <= 200:
            raise ValueError("alert_key invalida")
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 128:
            raise ValueError("actor obrigatorio")
        timestamp = _timestamp(occurred_at)
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM obs_alerts WHERE alert_key=?", (alert_key,)).fetchone()
            if row is None or row["status"] == "RESOLVED":
                return False
            con.execute("UPDATE obs_alerts SET status='ACKNOWLEDGED',acknowledged_by=?,last_seen=? WHERE alert_key=?",
                        (actor,timestamp,alert_key))
            self._append_event_tx(
                con, component=row["component"], event_type="ALERT_ACKNOWLEDGED",
                severity="INFO", payload={"alert_key":alert_key,"actor":actor},
                correlation_id=alert_key, occurred_at=timestamp,
            )
        return True

    def list_alerts(self, *, include_resolved: bool = False,
                    limit: int = 1000) -> list[dict]:
        if not isinstance(include_resolved, bool):
            raise ValueError("include_resolved deve ser bool")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100_000:
            raise ValueError("limit invalido")
        sql = "SELECT * FROM obs_alerts"
        if not include_resolved:
            sql += " WHERE status IN ('OPEN','ACKNOWLEDGED')"
        sql += " ORDER BY last_seen DESC LIMIT ?"
        with self.db.connect() as con:
            rows = con.execute(sql, (limit,)).fetchall()
        return [{**dict(row), "details": json.loads(row["details"])} for row in rows]
