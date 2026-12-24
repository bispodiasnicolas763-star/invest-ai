"""Base de conhecimento local: documentos, chunks e busca TF-IDF.

- Persistencia SQLite propria (arquivo proprio, ex. <home>/brain.db);
  NUNCA escreve em bancos de risco/execucao.
- Busca TF-IDF com cosseno, calculada ao vivo (corpo pequeno); sem
  dependencias externas.
- Chunking por paragrafo com limite de tamanho (sem inventar texto).
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone

from investai_core.errors import StorageError, ValidationError
from investai_core.ids import new_id
from investai_core.storage import Database

_TOKEN_RE = re.compile(r"[a-z0-9]+")

STOPWORDS = frozenset(
    {
        # portugues
        "de", "a", "o", "e", "que", "do", "da", "em", "um", "uma",
        "para", "com", "na", "no", "se", "por", "mais", "os", "as",
        "dos", "das", "ao", "ao", "ele", "ela", "mas", "ou", "se",
        # ingles
        "the", "and", "for", "with", "that", "this", "from", "are",
        "was", "were", "been", "have", "has", "had", "not", "you",
        "all", "can", "her", "his", "its", "our", "their", "will",
        "into", "than", "then", "when", "what", "which", "who",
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


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_id: str
    text: str
    position: int


def tokenize(text: str) -> list:
    """Minusculas + alfanumericos, sem stopwords."""
    return [
        token
        for token in _TOKEN_RE.findall(text.lower())
        if token not in STOPWORDS and len(token) > 1
    ]


def chunk_text(text: str, max_chars: int = 600) -> list:
    """Divide por paragrafo; paragrafos grandes viram janelas."""
    paragraphs = [
        block.strip()
        for block in re.split(r"\n\s*\n", text)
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
            # corta no ultimo espaco quando possivel
            if end < len(paragraph):
                space = paragraph.rfind(" ", start, end)
                if space > start:
                    end = space
            piece = paragraph[start:end].strip()
            if piece:
                chunks.append(piece)
            start = end
    return chunks or ([text.strip()] if text.strip() else [])


class KnowledgeBase:
    """Armaziona documentos e recupera por relevancia TF-IDF."""

    def __init__(self, database: Database):
        self.db = database
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS kb_documents ("
                "id TEXT PRIMARY KEY,"
                "title TEXT NOT NULL,"
                "source TEXT NOT NULL,"
                "kind TEXT NOT NULL,"
                "created_at TEXT NOT NULL)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS kb_chunks ("
                "id TEXT PRIMARY KEY,"
                "doc_id TEXT NOT NULL,"
                "position INTEGER NOT NULL,"
                "text TEXT NOT NULL,"
                "FOREIGN KEY(doc_id) REFERENCES kb_documents(id))"
            )
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_kb_chunks_doc "
                "ON kb_chunks (doc_id, position)"
            )

    def add_document(self, title: str, source: str, text: str,
                     kind: str = "note") -> str:
        """Adiciona documento e retorna o id."""
        if not title or not isinstance(title, str):
            raise ValidationError("Documento sem titulo")
        if not isinstance(text, str) or not text.strip():
            raise ValidationError("Documento sem texto")

        doc_id = new_id("doc")
        pieces = chunk_text(text)
        if not pieces:
            raise ValidationError("Documento sem conteudo aproveitavel")
        created = datetime.now(timezone.utc).isoformat()

        with self.db.connect() as con:
            con.execute(
                "INSERT INTO kb_documents "
                "(id, title, source, kind, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (doc_id, title, source, kind, created),
            )
            con.executemany(
                "INSERT INTO kb_chunks (id, doc_id, position, text) "
                "VALUES (?, ?, ?, ?)",
                [
                    (new_id("chk"), doc_id, position, piece)
                    for position, piece in enumerate(pieces)
                ],
            )
        return doc_id

    def remove_document(self, doc_id: str) -> int:
        with self.db.connect() as con:
            cur = con.execute(
                "DELETE FROM kb_chunks WHERE doc_id = ?", (doc_id,)
            )
            removed = cur.rowcount
            con.execute(
                "DELETE FROM kb_documents WHERE id = ?", (doc_id,)
            )
        return removed

    def document(self, doc_id: str) -> Document | None:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT d.*, "
                "(SELECT COUNT(*) FROM kb_chunks c "
                " WHERE c.doc_id = d.id) AS chunk_count "
                "FROM kb_documents d WHERE d.id = ?",
                (doc_id,),
            ).fetchone()
        if row is None:
            return None
        return Document(
            id=row["id"],
            title=row["title"],
            source=row["source"],
            kind=row["kind"],
            created_at=row["created_at"],
            chunk_count=row["chunk_count"],
        )

    def documents(self) -> list:
        with self.db.connect() as con:
            rows = con.execute(
                "SELECT id FROM kb_documents ORDER BY created_at"
            ).fetchall()
        return [self.document(row["id"]) for row in rows]

    def count_chunks(self) -> int:
        with self.db.connect() as con:
            return int(
                con.execute(
                    "SELECT COUNT(*) FROM kb_chunks"
                ).fetchone()[0]
            )

    # -------------------------------------------------------------- #
    def search(self, query: str, top_k: int = 5) -> list:
        """Busca TF-IDF/cosseno; retorna [(Chunk, score, Document)]."""
        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        with self.db.connect() as con:
            chunk_rows = con.execute(
                "SELECT * FROM kb_chunks ORDER BY doc_id, position"
            ).fetchall()
            doc_rows = con.execute(
                "SELECT * FROM kb_documents"
            ).fetchall()

        if not chunk_rows:
            return []

        docs = {row["id"]: row for row in doc_rows}
        n_docs = len(chunk_rows)

        # df por termo
        df: Counter = Counter()
        chunk_tokens = {}
        for row in chunk_rows:
            tokens = tokenize(row["text"])
            chunk_tokens[row["id"]] = tokens
            df.update(set(tokens))

        def idf(term: str) -> float:
            return math.log((n_docs + 1) / (df.get(term, 0) + 1)) + 1.0

        query_vec = Counter(query_tokens)
        query_norm = math.sqrt(
            sum((count * idf(term)) ** 2
                for term, count in query_vec.items())
        )
        if query_norm == 0:
            return []

        results = []
        for row in chunk_rows:
            tokens = chunk_tokens[row["id"]]
            if not tokens:
                continue
            counts = Counter(tokens)
            vec_norm = math.sqrt(
                sum((count * idf(term)) ** 2
                    for term, count in counts.items())
            )
            if vec_norm == 0:
                continue
            dot = sum(
                query_vec[term] * counts[term] * idf(term) ** 2
                for term in query_vec
                if term in counts
            )
            score = dot / (query_norm * vec_norm)
            if score > 0:
                chunk = Chunk(
                    id=row["id"],
                    doc_id=row["doc_id"],
                    text=row["text"],
                    position=row["position"],
                )
                doc = docs.get(row["doc_id"])
                document = None
                if doc is not None:
                    document = Document(
                        id=doc["id"],
                        title=doc["title"],
                        source=doc["source"],
                        kind=doc["kind"],
                        created_at=doc["created_at"],
                    )
                results.append((chunk, score, document))

        results.sort(key=lambda item: item[1], reverse=True)
        return results[:top_k]
