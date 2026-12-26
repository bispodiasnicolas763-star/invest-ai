"""HTTP minimo para providers publicos (biblioteca padrao).

Sem chaves, sem sessoes, sem cookies: apenas GET JSON. Qualquer falha
de rede/parse vira ProviderError — nunca dados inventados.
"""

import json
import socket
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DEFAULT_TIMEOUT = 10.0
USER_AGENT = "invest-ai-data/0.1"


def get_json(url: str, params: dict | None = None, timeout: float = DEFAULT_TIMEOUT):
    """GET JSON com tratamento uniforme de falhas."""
    from investai_core.errors import ProviderError

    query = urlencode({k: v for k, v in (params or {}).items() if v is not None})
    full = f"{url}?{query}" if query else url
    request = Request(full, headers={"User-Agent": USER_AGENT})

    try:
        with urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                raise ProviderError(f"HTTP {status} em {url}")
            body = response.read()
    except HTTPError as exc:
        # HTTPError tambem e um response file-like; em varias plataformas o
        # objeto mantem o socket/arquivo aberto ate close() explicito. Fechar
        # aqui evita ResourceWarning em respostas como HTTP 429/503.
        response = getattr(exc, "fp", None)
        if response is not None:
            try:
                response.close()
            except (OSError, ValueError):
                # A falha no fechamento nao deve ocultar o status HTTP original.
                pass
        raise ProviderError(f"HTTP {exc.code} em {url}") from None
    except (URLError, socket.timeout, TimeoutError, OSError) as exc:
        raise ProviderError(
            f"Falha de rede ao acessar {url}: {exc}"
        ) from exc

    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ProviderError(
            f"Resposta invalida (JSON) de {url}: {exc}"
        ) from exc
