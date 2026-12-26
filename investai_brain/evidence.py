"""Evidencias: registro, avaliacao de resultado e escore combinado.

O ledger e a memoria de longo prazo do Brain: afirmações com fonte,
confianca declarada e avaliacao posterior (0..1). Nada aqui escreve em
registros financeiros — e apenas dado consultivo.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite
from numbers import Real

from investai_core.errors import ValidationError
from investai_core.ids import new_id
from investai_core.storage import Database


@dataclass(frozen=True)
class Evidence:
    id: str
    claim: str
    source: str
    confidence: float
    created_at: str
    meta: dict


class EvidenceLedger:
    """Livro de evidencias com avaliacao de resultados."""

    def __init__(self, database: Database):
        self.db = database
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS kb_evidence ("
                "id TEXT PRIMARY KEY,"
                "claim TEXT NOT NULL,"
                "source TEXT NOT NULL,"
                "confidence REAL NOT NULL,"
                "created_at TEXT NOT NULL,"
                "meta TEXT NOT NULL DEFAULT '{}')"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS kb_evidence_evals ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "evidence_id TEXT NOT NULL,"
                "score REAL NOT NULL,"
                "note TEXT,"
                "evaluated_at TEXT NOT NULL,"
                "FOREIGN KEY(evidence_id) "
                "REFERENCES kb_evidence(id))"
            )

    @staticmethod
    def _validate_confidence(confidence: float) -> float:
        if isinstance(confidence, bool) or not isinstance(confidence, Real):
            raise ValidationError("confidence deve ser numerica")
        try:
            value = float(confidence)
        except (OverflowError, TypeError, ValueError):
            raise ValidationError("confidence deve ser finita") from None
        if not isfinite(value) or not 0.0 <= value <= 1.0:
            raise ValidationError(
                f"confidence invalida: {confidence} (esperado 0..1)"
            )
        return value

    def record(self, claim: str, source: str, confidence: float,
               meta: dict | None = None) -> str:
        """Registra uma evidencia; retorna o id."""
        if not isinstance(claim, str) or not claim.strip():
            raise ValidationError("Evidencia sem afirmacao")
        if not isinstance(source, str) or not source.strip():
            raise ValidationError("Evidencia sem fonte")
        confidence = self._validate_confidence(confidence)

        import json

        if meta is None:
            meta = {}
        if not isinstance(meta, dict):
            raise ValidationError("meta da evidencia deve ser um objeto")
        try:
            meta_json = json.dumps(
                meta, ensure_ascii=False, sort_keys=True, allow_nan=False
            )
        except (TypeError, ValueError, OverflowError):
            raise ValidationError(
                "meta deve conter apenas dados JSON finitos"
            ) from None

        evidence_id = new_id("ev")
        created = datetime.now(timezone.utc).isoformat()
        with self.db.connect() as con:
            con.execute(
                "INSERT INTO kb_evidence "
                "(id, claim, source, confidence, created_at, meta) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (evidence_id, claim.strip(), source.strip(), confidence,
                 created, meta_json),
            )
        return evidence_id

    def get(self, evidence_id: str) -> Evidence | None:
        import json

        with self.db.connect() as con:
            row = con.execute(
                "SELECT * FROM kb_evidence WHERE id = ?",
                (evidence_id,),
            ).fetchone()
        if row is None:
            return None
        return Evidence(
            id=row["id"],
            claim=row["claim"],
            source=row["source"],
            confidence=row["confidence"],
            created_at=row["created_at"],
            meta=json.loads(row["meta"]),
        )

    def list(self, source: str | None = None) -> list:
        with self.db.connect() as con:
            if source is None:
                rows = con.execute(
                    "SELECT id FROM kb_evidence ORDER BY created_at"
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT id FROM kb_evidence WHERE source = ? "
                    "ORDER BY created_at",
                    (source,),
                ).fetchall()
        return [self.get(row["id"]) for row in rows]

    def evaluate(self, evidence_id: str, score: float,
                 note: str | None = None) -> int:
        """Avalia o RESULTADO de uma evidencia (0..1)."""
        if not isinstance(evidence_id, str) or not evidence_id:
            raise ValidationError("evidence_id invalido")
        score = self._validate_confidence(score)
        if note is not None and not isinstance(note, str):
            raise ValidationError("note deve ser texto ou None")
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            exists = con.execute(
                "SELECT 1 FROM kb_evidence WHERE id = ?", (evidence_id,)
            ).fetchone()
            if exists is None:
                raise ValidationError(
                    f"Evidencia inexistente: {evidence_id}"
                )
            cur = con.execute(
                "INSERT INTO kb_evidence_evals "
                "(evidence_id, score, note, evaluated_at) "
                "VALUES (?, ?, ?, ?)",
                (evidence_id, score, note,
                 datetime.now(timezone.utc).isoformat()),
            )
        return int(cur.lastrowid)

    def evaluations(self, evidence_id: str) -> list:
        with self.db.connect() as con:
            rows = con.execute(
                "SELECT score, note, evaluated_at "
                "FROM kb_evidence_evals WHERE evidence_id = ? "
                "ORDER BY id",
                (evidence_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def score(evidence: Evidence, evaluations: list) -> float:
        """Escore combinado: confianca x media das avaliacoes.

        Sem avaliacao ainda: confianca x 0.5 (resultado DESCONHECIDO —
        marcado, nunca confundido com sucesso).
        """
        if not evaluations:
            return evidence.confidence * 0.5
        mean = sum(e["score"] for e in evaluations) / len(evaluations)
        return evidence.confidence * mean

    def summary(self) -> dict:
        with self.db.connect() as con:
            total = con.execute(
                "SELECT COUNT(*) FROM kb_evidence"
            ).fetchone()[0]
            evaluated = con.execute(
                "SELECT COUNT(DISTINCT evidence_id) "
                "FROM kb_evidence_evals"
            ).fetchone()[0]
            pending_rows = con.execute(
                "SELECT confidence FROM kb_evidence e "
                "WHERE NOT EXISTS ("
                "SELECT 1 FROM kb_evidence_evals v "
                "WHERE v.evidence_id = e.id)"
            ).fetchall()
        pending = [row["confidence"] for row in pending_rows]
        return {
            "total": int(total),
            "evaluated": int(evaluated),
            "pending": int(len(pending)),
            "mean_pending_confidence": (
                sum(pending) / len(pending) if pending else 0.0
            ),
        }
