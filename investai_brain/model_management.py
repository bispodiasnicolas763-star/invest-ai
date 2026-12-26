"""Gerenciamento de modelos: registry com cards e ciclo de vida.

"Modelos" aqui sao componentes deterministicos do Brain (regras,
estatisticas de sinais) — nenhum peso treinado externo e carregado.
Ciclo de vida: CANDIDATE -> ACTIVE -> DEPRECATED (um ACTIVE por tipo).
"""

from dataclasses import dataclass
from datetime import datetime, timezone

from investai_core.errors import ValidationError
from investai_core.ids import new_id
from investai_core.storage import Database

VALID_STATUSES = ("CANDIDATE", "ACTIVE", "DEPRECATED")


@dataclass(frozen=True)
class ModelCard:
    id: str
    name: str
    version: int
    kind: str
    status: str
    description: str
    params: dict
    created_at: str


class ModelRegistry:
    """Registry persistente de modelos do Brain."""

    def __init__(self, database: Database):
        self.db = database
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS kb_models ("
                "id TEXT PRIMARY KEY,"
                "name TEXT NOT NULL,"
                "version INTEGER NOT NULL,"
                "kind TEXT NOT NULL,"
                "status TEXT NOT NULL,"
                "description TEXT NOT NULL,"
                "params TEXT NOT NULL,"
                "created_at TEXT NOT NULL, "
                "UNIQUE(name, version))"
            )

    def register(self, name: str, kind: str, params: dict,
                 description: str = "",
                 status: str = "CANDIDATE") -> ModelCard:
        import json

        if not name or not kind:
            raise ValidationError("Modelo exige nome e tipo")
        if status not in VALID_STATUSES:
            raise ValidationError(
                f"Status invalido: {status} {VALID_STATUSES}"
            )
        created = datetime.now(timezone.utc).isoformat()

        with self.db.connect() as con:
            row = con.execute(
                "SELECT COALESCE(MAX(version), 0) FROM kb_models "
                "WHERE name = ?",
                (name,),
            ).fetchone()
            version = int(row[0]) + 1
            model_id = new_id("model")
            if status == "ACTIVE":
                self._demote_active(con, kind, keep=None)
            con.execute(
                "INSERT INTO kb_models "
                "(id, name, version, kind, status, description, "
                " params, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    model_id, name, version, kind, status,
                    description,
                    json.dumps(params, sort_keys=True, default=str),
                    created,
                ),
            )
        return ModelCard(
            id=model_id, name=name, version=version, kind=kind,
            status=status, description=description, params=params,
            created_at=created,
        )

    @staticmethod
    def _demote_active(con, kind: str, keep: str | None) -> None:
        con.execute(
            "UPDATE kb_models SET status = 'DEPRECATED' "
            "WHERE kind = ? AND status = 'ACTIVE' AND id != ?",
            (kind, keep or ""),
        )

    def promote(self, name: str, version: int | None = None) -> ModelCard:
        """Promove para ACTIVE (despromove o anterior do mesmo tipo)."""
        card = self.get(name, version)
        if card is None:
            raise ValidationError(f"Modelo inexistente: {name}")
        with self.db.connect() as con:
            self._demote_active(con, card.kind, keep=card.id)
            con.execute(
                "UPDATE kb_models SET status = 'ACTIVE' WHERE id = ?",
                (card.id,),
            )
        return self.get(name, card.version)

    def deprecate(self, name: str,
                  version: int | None = None) -> ModelCard:
        card = self.get(name, version)
        if card is None:
            raise ValidationError(f"Modelo inexistente: {name}")
        with self.db.connect() as con:
            con.execute(
                "UPDATE kb_models SET status = 'DEPRECATED' WHERE id = ?",
                (card.id,),
            )
        return self.get(name, card.version)

    def get(self, name: str, version: int | None = None) -> ModelCard | None:
        import json

        with self.db.connect() as con:
            if version is None:
                row = con.execute(
                    "SELECT * FROM kb_models WHERE name = ? "
                    "ORDER BY version DESC LIMIT 1",
                    (name,),
                ).fetchone()
            else:
                row = con.execute(
                    "SELECT * FROM kb_models "
                    "WHERE name = ? AND version = ?",
                    (name, version),
                ).fetchone()
        if row is None:
            return None
        return ModelCard(
            id=row["id"],
            name=row["name"],
            version=row["version"],
            kind=row["kind"],
            status=row["status"],
            description=row["description"],
            params=json.loads(row["params"]),
            created_at=row["created_at"],
        )

    def list_models(self, status: str | None = None,
                    kind: str | None = None) -> list:
        import json

        clauses = []
        params: list = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind)
        sql = "SELECT * FROM kb_models"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY name, version DESC"
        with self.db.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [
            ModelCard(
                id=row["id"], name=row["name"], version=row["version"],
                kind=row["kind"], status=row["status"],
                description=row["description"],
                params=json.loads(row["params"]),
                created_at=row["created_at"],
            )
            for row in rows
        ]
