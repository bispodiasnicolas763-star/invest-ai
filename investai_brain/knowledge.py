"""Base de conhecimento com procedencia, ciclo de vida e busca TF-IDF.

A camada preserva o mecanismo deterministico existente e acrescenta:
- hash SHA-256 do conteudo original e deduplicacao opcional;
- metadados de proveniencia/validade informados explicitamente;
- ciclo de vida CURRENT -> SUPERSEDED/RETRACTED;
- busca temporal que omite fontes expiradas e documentos retirados.

Trust tier e rotulo de catalogacao, nao uma verificacao automatica da fonte.
O modulo nao baixa fontes nem presume veracidade do material indexado.
"""

import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone

from investai_core.errors import StorageError, ValidationError
from investai_core.ids import new_id
from investai_core.storage import Database

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_METADATA_KEYS = {
    "source_type", "published_at", "effective_from", "effective_until",
    "trust_tier", "language", "tags", "extra",
}
_TRUST_TIERS = {"UNVERIFIED", "LOW", "MEDIUM", "HIGH"}
_LIFECYCLE = {"CURRENT", "SUPERSEDED", "RETRACTED"}

STOPWORDS = frozenset(
    {
        "de", "a", "o", "e", "que", "do", "da", "em", "um", "uma",
        "para", "com", "na", "no", "se", "por", "mais", "os", "as",
        "dos", "das", "ao", "ele", "ela", "mas", "ou", "the", "and",
        "for", "with", "that", "this", "from", "are", "was", "were",
        "been", "have", "has", "had", "not", "you", "all", "can", "her",
        "his", "its", "our", "their", "will", "into", "than", "then",
        "when", "what", "which", "who",
    }
)


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    source: str
    kind: str
    created_at: str
    chunk_count: int = 0
    content_hash: str = ""
    status: str = "CURRENT"
    source_type: str = "UNSPECIFIED"
    published_at: str | None = None
    effective_from: str | None = None
    effective_until: str | None = None
    trust_tier: str = "UNVERIFIED"
    language: str = "und"
    tags: tuple = ()


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_id: str
    text: str
    position: int


def tokenize(text: str) -> list:
    """Minusculas + alfanumericos, sem stopwords."""
    if not isinstance(text, str):
        raise ValidationError("Texto para tokenizacao deve ser string")
    return [
        token for token in _TOKEN_RE.findall(text.lower())
        if token not in STOPWORDS and len(token) > 1
    ]


def chunk_text(text: str, max_chars: int = 600) -> list:
    """Divide por paragrafo; paragrafos grandes viram janelas."""
    if not isinstance(text, str):
        raise ValidationError("Texto para chunking deve ser string")
    if (isinstance(max_chars, bool) or not isinstance(max_chars, int)
            or max_chars < 1):
        raise ValueError("max_chars deve ser inteiro >= 1")
    paragraphs = [
        block.strip() for block in re.split(r"\n\s*\n", text)
        if block.strip()
    ]
    chunks = []
    for paragraph in paragraphs:
        if len(paragraph) <= max_chars:
            chunks.append(paragraph)
            continue
        start = 0
        while start < len(paragraph):
            end = min(start + max_chars, len(paragraph))
            if end < len(paragraph):
                space = paragraph.rfind(" ", start, end)
                if space > start:
                    end = space
            piece = paragraph[start:end].strip()
            if piece:
                chunks.append(piece)
            start = end
    return chunks or ([text.strip()] if text.strip() else [])


def _aware_iso(value, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} deve ser ISO-8601 com fuso ou None")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        raise ValidationError(f"{name} nao e uma data ISO-8601 valida") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValidationError(f"{name} deve incluir fuso horario")
    return parsed.astimezone(timezone.utc).isoformat()


def _normalize_metadata(metadata: dict | None) -> dict:
    if metadata is None:
        metadata = {}
    if not isinstance(metadata, Mapping):
        raise ValidationError("metadata deve ser um mapeamento")
    unknown = set(metadata) - _METADATA_KEYS
    if unknown:
        raise ValidationError(f"Metadados desconhecidos: {sorted(unknown)}")

    source_type = metadata.get("source_type", "UNSPECIFIED")
    language = metadata.get("language", "und")
    trust_tier = metadata.get("trust_tier", "UNVERIFIED")
    for name, value, limit in (
        ("source_type", source_type, 64),
        ("language", language, 24),
        ("trust_tier", trust_tier, 16),
    ):
        if (not isinstance(value, str) or not value.strip()
                or len(value.strip()) > limit):
            raise ValidationError(f"{name} deve ser texto nao-vazio de ate {limit} caracteres")
    trust_tier = trust_tier.strip().upper()
    if trust_tier not in _TRUST_TIERS:
        raise ValidationError(f"trust_tier deve ser um de {sorted(_TRUST_TIERS)}")

    tags = metadata.get("tags", ())
    if (not isinstance(tags, (list, tuple)) or len(tags) > 50
            or any(not isinstance(tag, str) or not tag.strip() or len(tag) > 64
                   for tag in tags)):
        raise ValidationError("tags deve ser lista/tupla de ate 50 textos validos")
    normalized_tags = tuple(dict.fromkeys(tag.strip() for tag in tags))

    extra = metadata.get("extra", {})
    if not isinstance(extra, Mapping):
        raise ValidationError("extra deve ser um mapeamento JSON")
    try:
        extra_json = json.dumps(dict(extra), ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        raise ValidationError("extra deve conter apenas dados JSON") from None
    if len(extra_json.encode("utf-8")) > 32_768:
        raise ValidationError("extra excede 32 KiB")

    published_at = _aware_iso(metadata.get("published_at"), "published_at")
    effective_from = _aware_iso(metadata.get("effective_from"), "effective_from")
    effective_until = _aware_iso(metadata.get("effective_until"), "effective_until")
    if (effective_from and effective_until
            and effective_until <= effective_from):
        raise ValidationError("effective_until deve ser posterior a effective_from")

    return {
        "source_type": source_type.strip().upper(),
        "published_at": published_at,
        "effective_from": effective_from,
        "effective_until": effective_until,
        "trust_tier": trust_tier,
        "language": language.strip().lower(),
        "tags_json": json.dumps(normalized_tags, ensure_ascii=False),
        "extra_json": extra_json,
    }


class KnowledgeBase:
    """Armazena documentos e recupera por relevancia TF-IDF e validade."""

    def __init__(self, database: Database):
        self.db = database
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS kb_documents ("
                "id TEXT PRIMARY KEY, title TEXT NOT NULL, source TEXT NOT NULL, "
                "kind TEXT NOT NULL, created_at TEXT NOT NULL)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS kb_chunks ("
                "id TEXT PRIMARY KEY, doc_id TEXT NOT NULL, position INTEGER NOT NULL, "
                "text TEXT NOT NULL, FOREIGN KEY(doc_id) REFERENCES kb_documents(id) "
                "ON DELETE CASCADE)"
            )
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_kb_chunks_doc "
                "ON kb_chunks (doc_id, position)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS kb_document_metadata ("
                "doc_id TEXT PRIMARY KEY, content_hash TEXT NOT NULL, "
                "status TEXT NOT NULL DEFAULT 'CURRENT' "
                "CHECK(status IN ('CURRENT','SUPERSEDED','RETRACTED')), "
                "source_type TEXT NOT NULL DEFAULT 'UNSPECIFIED', "
                "published_at TEXT, effective_from TEXT, effective_until TEXT, "
                "trust_tier TEXT NOT NULL DEFAULT 'UNVERIFIED', language TEXT NOT NULL DEFAULT 'und', "
                "tags_json TEXT NOT NULL DEFAULT '[]', extra_json TEXT NOT NULL DEFAULT '{}', "
                "superseded_by TEXT, retraction_reason TEXT, "
                "FOREIGN KEY(doc_id) REFERENCES kb_documents(id) ON DELETE CASCADE)"
            )
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_kb_meta_status_hash "
                "ON kb_document_metadata (status, content_hash)"
            )
            # Backfill idempotente para bancos criados antes desta versao.
            missing = con.execute(
                "SELECT d.id FROM kb_documents d LEFT JOIN kb_document_metadata m "
                "ON m.doc_id=d.id WHERE m.doc_id IS NULL"
            ).fetchall()
            for row in missing:
                chunks = con.execute(
                    "SELECT text FROM kb_chunks WHERE doc_id=? ORDER BY position",
                    (row["id"],),
                ).fetchall()
                raw = "\n\n".join(item["text"] for item in chunks)
                digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
                con.execute(
                    "INSERT INTO kb_document_metadata (doc_id,content_hash) VALUES (?,?)",
                    (row["id"], digest),
                )

    @staticmethod
    def content_digest(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def find_duplicate(self, text: str, *, current_only: bool = True) -> Document | None:
        if not isinstance(text, str) or not text.strip():
            raise ValidationError("Texto de deduplicacao vazio ou invalido")
        digest = self.content_digest(text)
        sql = (
            "SELECT d.id FROM kb_documents d JOIN kb_document_metadata m "
            "ON m.doc_id=d.id WHERE m.content_hash=?"
        )
        params: list = [digest]
        if current_only:
            sql += " AND m.status='CURRENT'"
        sql += " ORDER BY d.created_at LIMIT 1"
        with self.db.connect() as con:
            row = con.execute(sql, params).fetchone()
        return self.document(row["id"]) if row else None

    def add_document(self, title: str, source: str, text: str,
                     kind: str = "note", *, metadata: dict | None = None,
                     deduplicate: bool = False) -> str:
        """Adiciona documento com hash/procedencia; deduplicacao e opcional."""
        for name, value in (("title", title), ("source", source), ("kind", kind)):
            if not isinstance(value, str) or not value.strip():
                raise ValidationError(f"Documento sem {name}")
        if not isinstance(text, str) or not text.strip():
            raise ValidationError("Documento sem texto")
        if len(text) > 2_000_000:
            raise ValidationError("Documento excede o limite de 2 MB de texto")
        if not isinstance(deduplicate, bool):
            raise ValidationError("deduplicate deve ser booleano")

        normalized = _normalize_metadata(metadata)
        digest = self.content_digest(text)
        doc_id = new_id("doc")
        pieces = chunk_text(text)
        if len(pieces) > 10_000:
            raise ValidationError("Documento excede 10.000 chunks")
        if not pieces:
            raise ValidationError("Documento sem conteudo aproveitavel")
        created = datetime.now(timezone.utc).isoformat()

        with self.db.connect() as con:
            if deduplicate:
                # Serializa a verificacao + insercao para evitar duplicatas em
                # chamadas concorrentes do mesmo banco SQLite.
                con.execute("BEGIN IMMEDIATE")
                existing = con.execute(
                    "SELECT d.id FROM kb_documents d JOIN kb_document_metadata m "
                    "ON m.doc_id=d.id WHERE m.content_hash=? AND m.status='CURRENT' "
                    "ORDER BY d.created_at LIMIT 1", (digest,)
                ).fetchone()
                if existing is not None:
                    return existing["id"]
            con.execute(
                "INSERT INTO kb_documents (id,title,source,kind,created_at) VALUES (?,?,?,?,?)",
                (doc_id, title.strip(), source.strip(), kind.strip(), created),
            )
            con.executemany(
                "INSERT INTO kb_chunks (id,doc_id,position,text) VALUES (?,?,?,?)",
                [(new_id("chk"), doc_id, position, piece)
                 for position, piece in enumerate(pieces)],
            )
            con.execute(
                "INSERT INTO kb_document_metadata (doc_id,content_hash,source_type,"
                "published_at,effective_from,effective_until,trust_tier,language,tags_json,extra_json) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (doc_id, digest, normalized["source_type"], normalized["published_at"],
                 normalized["effective_from"], normalized["effective_until"],
                 normalized["trust_tier"], normalized["language"],
                 normalized["tags_json"], normalized["extra_json"]),
            )
        return doc_id

    def remove_document(self, doc_id: str) -> int:
        with self.db.connect() as con:
            cur = con.execute("DELETE FROM kb_chunks WHERE doc_id = ?", (doc_id,))
            removed = cur.rowcount
            con.execute("DELETE FROM kb_documents WHERE id = ?", (doc_id,))
        return removed

    def set_document_status(self, doc_id: str, status: str, *, reason: str | None = None,
                            superseded_by: str | None = None) -> None:
        """Altera ciclo de vida; documentos nao-currentes saem da busca padrao."""
        if not isinstance(status, str) or status not in _LIFECYCLE:
            raise ValidationError(f"status deve ser um de {sorted(_LIFECYCLE)}")
        if status == "RETRACTED" and (not isinstance(reason, str) or not reason.strip()):
            raise ValidationError("retract requer reason nao-vazio")
        if status == "SUPERSEDED":
            if not isinstance(superseded_by, str) or not superseded_by.strip():
                raise ValidationError("supersede requer superseded_by")
            if superseded_by == doc_id:
                raise ValidationError("documento nao pode substituir a si proprio")
        with self.db.connect() as con:
            row = con.execute(
                "SELECT status FROM kb_document_metadata WHERE doc_id=?", (doc_id,)
            ).fetchone()
            if row is None:
                raise ValidationError(f"Documento inexistente: {doc_id}")
            if row["status"] != "CURRENT":
                raise ValidationError("Somente documento CURRENT pode mudar de ciclo de vida")
            if status == "SUPERSEDED":
                target = con.execute(
                    "SELECT status FROM kb_document_metadata WHERE doc_id=?", (superseded_by,)
                ).fetchone()
                if target is None or target["status"] != "CURRENT":
                    raise ValidationError("Documento substituto deve existir e estar CURRENT")
            con.execute(
                "UPDATE kb_document_metadata SET status=?, retraction_reason=?, superseded_by=? "
                "WHERE doc_id=?",
                (status, reason.strip() if reason else None, superseded_by, doc_id),
            )

    def supersede_document(self, old_doc_id: str, new_doc_id: str) -> None:
        self.set_document_status(old_doc_id, "SUPERSEDED", superseded_by=new_doc_id)

    def retract_document(self, doc_id: str, reason: str) -> None:
        self.set_document_status(doc_id, "RETRACTED", reason=reason)

    @staticmethod
    def _document_from_row(row, chunk_count: int | None = None) -> Document:
        tags = json.loads(row["tags_json"] or "[]") if "tags_json" in row.keys() else []
        document_id = row["doc_id"] if "doc_id" in row.keys() else row["id"]
        return Document(
            id=document_id, title=row["title"], source=row["source"],
            kind=row["kind"], created_at=row["created_at"],
            chunk_count=(row["chunk_count"] if chunk_count is None and "chunk_count" in row.keys()
                         else (chunk_count or 0)),
            content_hash=row["content_hash"] if "content_hash" in row.keys() else "",
            status=row["status"] if "status" in row.keys() else "CURRENT",
            source_type=row["source_type"] if "source_type" in row.keys() else "UNSPECIFIED",
            published_at=row["published_at"] if "published_at" in row.keys() else None,
            effective_from=row["effective_from"] if "effective_from" in row.keys() else None,
            effective_until=row["effective_until"] if "effective_until" in row.keys() else None,
            trust_tier=row["trust_tier"] if "trust_tier" in row.keys() else "UNVERIFIED",
            language=row["language"] if "language" in row.keys() else "und",
            tags=tuple(tags),
        )

    def document(self, doc_id: str) -> Document | None:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT d.*, (SELECT COUNT(*) FROM kb_chunks c WHERE c.doc_id=d.id) AS chunk_count, "
                "m.content_hash,m.status,m.source_type,m.published_at,m.effective_from,"
                "m.effective_until,m.trust_tier,m.language,m.tags_json "
                "FROM kb_documents d LEFT JOIN kb_document_metadata m ON m.doc_id=d.id "
                "WHERE d.id=?", (doc_id,),
            ).fetchone()
        return self._document_from_row(row) if row else None

    def document_metadata(self, doc_id: str) -> dict | None:
        """Retorna procedencia completa, inclusive extra e motivo de retirada."""
        with self.db.connect() as con:
            row = con.execute(
                "SELECT * FROM kb_document_metadata WHERE doc_id=?", (doc_id,)
            ).fetchone()
        if row is None:
            return None
        return {
            "doc_id": row["doc_id"],
            "content_hash": row["content_hash"],
            "status": row["status"],
            "source_type": row["source_type"],
            "published_at": row["published_at"],
            "effective_from": row["effective_from"],
            "effective_until": row["effective_until"],
            "trust_tier": row["trust_tier"],
            "language": row["language"],
            "tags": json.loads(row["tags_json"]),
            "extra": json.loads(row["extra_json"]),
            "superseded_by": row["superseded_by"],
            "retraction_reason": row["retraction_reason"],
        }

    def documents(self, *, include_non_current: bool = True) -> list:
        sql = "SELECT id FROM kb_documents"
        if not include_non_current:
            sql += " WHERE id IN (SELECT doc_id FROM kb_document_metadata WHERE status='CURRENT')"
        sql += " ORDER BY created_at"
        with self.db.connect() as con:
            rows = con.execute(sql).fetchall()
        return [self.document(row["id"]) for row in rows]

    def count_chunks(self) -> int:
        with self.db.connect() as con:
            return int(con.execute("SELECT COUNT(*) FROM kb_chunks").fetchone()[0])

    def search(self, query: str, top_k: int = 5, *, as_of: datetime | None = None,
               statuses: tuple = ("CURRENT",)) -> list:
        """Busca TF-IDF apenas em documentos validos para `as_of` e status."""
        if not isinstance(query, str):
            raise ValidationError("query deve ser texto")
        if len(query) > 20_000:
            raise ValidationError("query excede 20.000 caracteres")
        if (isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 100):
            raise ValueError("top_k deve ser inteiro entre 1 e 100")
        if (not isinstance(statuses, (tuple, list)) or not statuses
                or any(not isinstance(s, str) or s not in _LIFECYCLE for s in statuses)):
            raise ValueError("statuses deve conter estados de ciclo de vida validos")
        if as_of is None:
            as_of = datetime.now(timezone.utc)
        if (not isinstance(as_of, datetime) or as_of.tzinfo is None
                or as_of.utcoffset() is None):
            raise ValidationError("as_of deve ser datetime com fuso horario")
        as_of_iso = as_of.astimezone(timezone.utc).isoformat()
        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        placeholders = ",".join("?" for _ in statuses)
        with self.db.connect() as con:
            rows = con.execute(
                "SELECT c.*,d.title,d.source,d.kind,d.created_at,m.content_hash,m.status,"
                "m.source_type,m.published_at,m.effective_from,m.effective_until,"
                "m.trust_tier,m.language,m.tags_json "
                "FROM kb_chunks c JOIN kb_documents d ON d.id=c.doc_id "
                "JOIN kb_document_metadata m ON m.doc_id=d.id "
                f"WHERE m.status IN ({placeholders}) ORDER BY c.doc_id,c.position",
                tuple(statuses),
            ).fetchall()

        valid_rows = [
            row for row in rows
            if (row["effective_from"] is None or row["effective_from"] <= as_of_iso)
            and (row["effective_until"] is None or as_of_iso < row["effective_until"])
        ]
        if not valid_rows:
            return []
        n_docs = len(valid_rows)
        df: Counter = Counter()
        chunk_tokens = {}
        for row in valid_rows:
            tokens = tokenize(row["text"])
            chunk_tokens[row["id"]] = tokens
            df.update(set(tokens))

        def idf(term: str) -> float:
            return math.log((n_docs + 1) / (df.get(term, 0) + 1)) + 1.0

        query_vec = Counter(query_tokens)
        query_norm = math.sqrt(sum((count * idf(term)) ** 2
                                   for term, count in query_vec.items()))
        if query_norm == 0:
            return []

        results = []
        for row in valid_rows:
            tokens = chunk_tokens[row["id"]]
            if not tokens:
                continue
            counts = Counter(tokens)
            vec_norm = math.sqrt(sum((count * idf(term)) ** 2
                                     for term, count in counts.items()))
            if vec_norm == 0:
                continue
            dot = sum(query_vec[term] * counts[term] * idf(term) ** 2
                      for term in query_vec if term in counts)
            score = dot / (query_norm * vec_norm)
            if score > 0:
                chunk = Chunk(row["id"], row["doc_id"], row["text"], row["position"])
                doc = self._document_from_row(row)
                results.append((chunk, score, doc))
        results.sort(key=lambda item: (-item[1], item[0].doc_id, item[0].position))
        return results[:top_k]
