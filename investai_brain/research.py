"""Indexacao de pesquisa: documentos do projeto viram conhecimento.

Indexa APENAS arquivos .md/.txt do proprio repositorio (fonte
declarada). Nada e baixado da internet nem de corretora.
"""

from pathlib import Path

from investai_brain.knowledge import KnowledgeBase, tokenize
from investai_core.errors import ValidationError

SUPPORTED_SUFFIXES = (".md", ".txt")


class ResearchIndexer:
    """Indice de documentos de pesquisa na KnowledgeBase."""

    def __init__(self, knowledge: KnowledgeBase):
        self.knowledge = knowledge

    def index_text(self, title: str, source: str, text: str, *,
                   metadata: dict | None = None, deduplicate: bool = False) -> str:
        return self.knowledge.add_document(
            title=title, source=source, text=text, kind="research",
            metadata=metadata, deduplicate=deduplicate,
        )

    def index_file(self, path, *, metadata: dict | None = None,
                   deduplicate: bool = False) -> str:
        file_path = Path(path)
        if file_path.suffix.lower() not in SUPPORTED_SUFFIXES:
            raise ValidationError(
                f"Tipo nao suportado: {file_path.suffix} "
                f"(use {SUPPORTED_SUFFIXES})"
            )
        if not file_path.is_file():
            raise ValidationError(f"Arquivo inexistente: {file_path}")
        text = file_path.read_text(encoding="utf-8", errors="replace")
        file_metadata = {"source_type": "PROJECT_FILE"}
        if metadata:
            file_metadata.update(metadata)
        return self.index_text(
            title=file_path.name,
            source=str(file_path),
            text=text,
            metadata=file_metadata,
            deduplicate=deduplicate,
        )

    def index_directory(self, directory, pattern: str = "*.md", *,
                        metadata: dict | None = None, deduplicate: bool = False) -> list:
        """Indexa todos os arquivos compativeis; retorna os ids."""
        root = Path(directory)
        if not root.is_dir():
            raise ValidationError(f"Diretorio inexistente: {root}")
        ids = []
        for path in sorted(root.rglob(pattern)):
            if path.suffix.lower() not in SUPPORTED_SUFFIXES:
                continue
            ids.append(self.index_file(path, metadata=metadata, deduplicate=deduplicate))
        return ids

    @staticmethod
    def top_terms(text: str, limit: int = 10) -> list:
        """Termos mais frequentes do texto (pos-processamento)."""
        from collections import Counter

        counts = Counter(tokenize(text))
        return [
            term for term, _ in counts.most_common(limit)
        ]
