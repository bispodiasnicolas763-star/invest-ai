"""Aprendizado baseado em resultados (deterministico, sem LLM).

Mecanico real: cada evidencia avaliada pode carregar em `meta` um
sinal (ex.: {"signal": "ma_cross"}). O learner mantem uma media
movel (EMA) do resultado por sinal e produz RECOMENDACOES — nunca
ordens. O processamento e idempotente (cada avaliacao 1x).
"""

from datetime import datetime, timezone

from investai_core.errors import ValidationError
from investai_core.storage import Database


class OutcomeLearner:
    """Aprende qualidade de sinais a partir do ledger de evidencias."""

    def __init__(self, database: Database, alpha: float = 0.3):
        if not 0 < alpha <= 1:
            raise ValueError("alpha deve estar em (0, 1]")
        self.db = database
        self.alpha = float(alpha)
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS kb_signal_stats ("
                "signal TEXT PRIMARY KEY,"
                "ema REAL NOT NULL,"
                "count INTEGER NOT NULL,"
                "updated_at TEXT NOT NULL)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS kb_learning_events ("
                "evidence_id TEXT PRIMARY KEY,"
                "signal TEXT NOT NULL,"
                "score REAL NOT NULL,"
                "learned_at TEXT NOT NULL)"
            )

    def observe(self, signal: str, score: float) -> dict:
        """Atualiza a EMA do sinal com um novo resultado (0..1)."""
        if not signal or not isinstance(signal, str):
            raise ValidationError("Sinal invalido")
        if not 0 <= score <= 1:
            raise ValidationError(f"Score invalido: {score}")

        now = datetime.now(timezone.utc).isoformat()
        with self.db.connect() as con:
            row = con.execute(
                "SELECT ema, count FROM kb_signal_stats "
                "WHERE signal = ?",
                (signal,),
            ).fetchone()
            if row is None:
                ema, count = float(score), 1
            else:
                ema = self.alpha * float(score) + (
                    1 - self.alpha
                ) * float(row["ema"])
                count = int(row["count"]) + 1
            con.execute(
                "INSERT INTO kb_signal_stats "
                "(signal, ema, count, updated_at) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(signal) DO UPDATE SET "
                "ema = excluded.ema, count = excluded.count, "
                "updated_at = excluded.updated_at",
                (signal, ema, count, now),
            )
        return {"signal": signal, "ema": ema, "count": count}

    def learn_from_ledger(self, ledger) -> int:
        """Processa avaliacoes NOVAS do ledger (idempotente).

        So evidencias com `meta.signal` participam. Retorna o numero
        de avaliacoes incorporadas nesta chamada.
        """
        import json

        with self.db.connect() as con:
            done = {
                row[0]
                for row in con.execute(
                    "SELECT evidence_id FROM kb_learning_events"
                ).fetchall()
            }

        learned = 0
        with self.db.connect() as con:
            rows = con.execute(
                "SELECT e.id, e.meta, v.score "
                "FROM kb_evidence e "
                "JOIN (SELECT evidence_id, MAX(id) AS last_id, "
                "      score FROM kb_evidence_evals "
                "      GROUP BY evidence_id) v "
                "ON v.evidence_id = e.id "
                "ORDER BY e.id"
            ).fetchall()
            for row in rows:
                evidence_id = row["id"]
                if evidence_id in done:
                    continue
                meta = json.loads(row["meta"])
                signal = meta.get("signal")
                if not signal:
                    continue
                score = float(row["score"])
                # atualiza estatistica
                stat_row = con.execute(
                    "SELECT ema, count FROM kb_signal_stats "
                    "WHERE signal = ?",
                    (signal,),
                ).fetchone()
                if stat_row is None:
                    ema, count = score, 1
                else:
                    ema = self.alpha * score + (
                        1 - self.alpha
                    ) * float(stat_row["ema"])
                    count = int(stat_row["count"]) + 1
                con.execute(
                    "INSERT INTO kb_signal_stats "
                    "(signal, ema, count, updated_at) "
                    "VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(signal) DO UPDATE SET "
                    "ema = excluded.ema, count = excluded.count, "
                    "updated_at = excluded.updated_at",
                    (
                        signal, ema, count,
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )
                con.execute(
                    "INSERT OR IGNORE INTO kb_learning_events "
                    "(evidence_id, signal, score, learned_at) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        evidence_id, signal, score,
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )
                learned += 1
        return learned

    def weights(self) -> dict:
        """{sinal: ema} — qualidade aprendida (0..1)."""
        with self.db.connect() as con:
            rows = con.execute(
                "SELECT signal, ema FROM kb_signal_stats"
            ).fetchall()
        return {row["signal"]: float(row["ema"]) for row in rows}

    def recommend(self, min_count: int = 1,
                  min_weight: float = 0.5) -> list:
        """Sinais com resultado medio >= limiar (RECOMENDACAO, nao
        autorizacao — quem executa e sempre o fluxo humano/gate)."""
        with self.db.connect() as con:
            rows = con.execute(
                "SELECT signal, ema, count FROM kb_signal_stats"
            ).fetchall()
        return sorted(
            [
                row["signal"]
                for row in rows
                if int(row["count"]) >= min_count
                and float(row["ema"]) >= min_weight
            ]
        )
