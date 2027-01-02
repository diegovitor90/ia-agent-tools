"""Decide quais links o agente pode abrir.

Uma página maliciosa pode tentar convencer o modelo a abrir um endereço que leva
trechos da conversa embutidos, como https://site-ruim.com/?dados=... Por isso o agente
só abre links que a própria pessoa enviou ou artigos da Wikipédia.
"""

import re
from collections.abc import Iterable
from urllib.parse import urlsplit

from langchain_core.messages import HumanMessage

WIKIPEDIA = {"pt.wikipedia.org", "en.wikipedia.org"}
# Aceita o endereço completo ou só o domínio, como "exemplo.com/pagina".
_LINK = re.compile(
    r"https?://[^\s<>\"']+|(?<![\w@.])(?:[\w-]+\.)+[^\W\d_]{2,}(?::\d+)?(?:[/?][^\s<>\"']*)?",
    re.IGNORECASE,
)


def normalizar(url: str) -> tuple[str, str, str] | None:
    """Reduz o link ao que importa na comparação: servidor, caminho e parâmetros."""
    if "://" not in url:
        url = f"https://{url}"
    try:
        partes = urlsplit(url)
    except ValueError:
        return None
    # netloc inclui usuário e senha, que também poderiam carregar dados.
    return partes.netloc.lower(), partes.path or "/", partes.query


def links_da_pessoa(mensagens: Iterable) -> set[tuple[str, str, str] | None]:
    links = set()
    for mensagem in mensagens:
        if isinstance(mensagem, HumanMessage):
            for achado in _LINK.findall(mensagem.text):
                # A pontuação da frase pode ficar grudada no fim do link.
                links |= {normalizar(achado), normalizar(achado.rstrip(".,;:!?)]}*"))}
    return links - {None}


def permitido(url: str, mensagens: Iterable) -> bool:
    alvo = normalizar(url)
    if alvo is None:
        return False
    return alvo[0] in WIKIPEDIA or alvo in links_da_pessoa(mensagens)
