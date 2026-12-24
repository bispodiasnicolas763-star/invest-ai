"""Identificadores e hash canonico de configuracao (reprodutibilidade I7)."""

import hashlib
import json
from uuid import uuid4


def new_id(prefix: str = "id") -> str:
    """Gera um identificador unico com prefixo legivel."""
    if not prefix or not isinstance(prefix, str):
        raise ValueError("Prefixo do id deve ser uma string nao-vazia.")
    return f"{prefix}_{uuid4().hex[:16]}"


def config_hash(payload) -> str:
    """Hash SHA-256 do JSON canonico (chaves ordenadas) de um payload.

    Usado por QUANT (backtest/experimentos) e BRAIN (evidencias) para
    garantir reprodutibilidade: mesmo payload => mesmo hash.
    """
    message = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(message).hexdigest()
