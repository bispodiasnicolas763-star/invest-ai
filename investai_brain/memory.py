"""Memoria episodica com decaimento temporal (relogio injetado).

Nada de dados financeiros aqui: conteudo consultivo (pesquisas,
decisoes de estudo, alertas de aprendizado).
"""

import json
from datetime import datetime, timezone

from investai_core.clock import Clock, SystemClock
from investai_core.errors import ValidationError
from investai_core.ids import new_id
from investai_core.storage import Database


class EpisodicMemory:
    """Memoria de eventos com saliencia + decaimento por idade."""

    def __init__(self, database: Database, clock: Clock | None = None,
                 half_life_hours: float = 72.0):
        if half_life_hours <= 0:
            raise ValueError("half_life_hours deve ser > 0")
        self.db = database
        self.clock = clock or SystemClock()
        self.half_life_hours = float(half_life_hours)
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS kb_memory ("
                "id TEXT PRIMARY KEY,"
                "ts TEXT NOT NULL,"
                "ts_epoch REAL NOT NULL,"
                "kind TEXT NOT NULL,"
                "content TEXT NOT NULL,"
                "salience REAL NOT NULL)"
            )

    def remember(self, kind: str, content, salience: float = 0.5
                 ) -> str:
        """Grava um evento; saliencia em 0..1."""
        if not kind or not isinstance(kind, str):
            raise ValidationError("Memoria sem tipo")
        if not 0 <= salience <= 1:
            raise ValidationError(
                f"Salience invalida: {salience}"
            )
        if isinstance(content, str):
            text = content
        else:
            text = json.dumps(content, ensure_ascii=False,
                              sort_keys=True, default=str)
        if not text.strip():
            raise ValidationError("Memoria vazia")

        now = self.clock.now()
        memory_id = new_id("mem")
        with self.db.connect() as con:
            con.execute(
                "INSERT INTO kb_memory "
                "(id, ts, ts_epoch, kind, content, salience) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    memory_id,
                    now.isoformat(),
                    now.timestamp(),
                    kind,
                    text,
                    float(salience),
                ),
            )
        return memory_id

    def score(self, salience: float, ts_epoch: float) -> float:
        """saliencia x decaimento exponencial (meia-vida configurada)."""
        age_hours = max(
            (self.clock.now().timestamp() - ts_epoch) / 3600.0, 0.0
        )
        decay = 0.5 ** (age_hours / self.half_life_hours)
        return salience * decay

    def recall(self, kind: str | None = None, query: str | None = None,
               limit: int = 10) -> list:
        """Retorna memorias ordenadas por score (salencia x idade).

        `query` filtra por substring no conteudo (sem LLM).
        """
        clauses = []
        params: list = []
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind)
        sql = "SELECT * FROM kb_memory"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY ts_epoch DESC"
        with self.db.connect() as con:
            rows = con.execute(sql, params).fetchall()

        results = []
        for row in rows:
            if query and query.lower() not in row["content"].lower():
                continue
            results.append(
                {
                    "id": row["id"],
                    "ts": row["ts"],
                    "kind": row["kind"],
                    "content": row["content"],
                    "score": self.score(
                        row["salience"], row["ts_epoch"]
                    ),
                }
            )
        results.sort(key=lambda item: item["score"], reverse=True)
        return results[:limit]

    def forget(self, min_score: float = 0.05) -> int:
        """Remove memorias com score atual abaixo do limiar."""
        with self.db.connect() as con:
            rows = con.execute(
                "SELECT id, salience, ts_epoch FROM kb_memory"
            ).fetchall()
            removable = [
                row["id"]
                for row in rows
                if self.score(row["salience"], row["ts_epoch"])
                < min_score
            ]
            con.executemany(
                "DELETE FROM kb_memory WHERE id = ?",
                [(memory_id,) for memory_id in removable],
            )
        return len(removable)

    def count(self) -> int:
        with self.db.connect() as con:
            return int(
                con.execute(
                    "SELECT COUNT(*) FROM kb_memory"
                ).fetchone()[0]
            )
