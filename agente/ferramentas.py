"""Ferramentas que o agente pode chamar. Nenhuma delas exige chave de API."""

import ast
import functools
import ipaddress
import operator
import re
import socket
from collections.abc import Callable
from typing import Annotated
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from langchain_core.tools import BaseTool, tool
from langgraph.prebuilt import InjectedState

from .idiomas import traduzir
from .links import permitido

LIMITE_BYTES = 2_000_000
LIMITE_TEXTO = 6_000
LIMITE_REDIRECIONAMENTOS = 5
CABECALHOS = {"User-Agent": "agente-ia-ferramentas/1.0 (projeto de estudo)"}


class ErroFerramenta(Exception):
    """Falha esperada, devolvida ao modelo para que ele tente outro caminho.

    Guarda a chave do texto em idiomas.py, para ser traduzida na hora de mostrar.
    """

    def __init__(self, chave: str, **dados):
        super().__init__(chave)
        self.chave, self.dados = chave, dados


def _segura(idioma: str):
    """Transforma falhas esperadas em texto, para o agente continuar rodando."""

    def decorar(funcao: Callable[..., str]) -> Callable[..., str]:
        @functools.wraps(funcao)
        def interna(*args, **kwargs) -> str:
            try:
                return funcao(*args, **kwargs)
            except ErroFerramenta as erro:
                chave, dados = erro.chave, erro.dados
            except httpx.HTTPStatusError as erro:
                chave, dados = "status", {"status": erro.response.status_code}
            except httpx.HTTPError as erro:
                chave, dados = "rede", {"tipo": type(erro).__name__}
            return traduzir(idioma, "erro") + traduzir(idioma, chave, **dados)

        return interna

    return decorar


# --- Calculadora -----------------------------------------------------------

_OPERACOES = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def avaliar_expressao(expressao: str) -> float:
    """Avalia aritmética percorrendo a árvore sintática, sem usar eval()."""
    if len(expressao) > 200:
        raise ErroFerramenta("expressao_longa")

    def visitar(no: ast.AST) -> float:
        if isinstance(no, ast.Constant) and type(no.value) in (int, float):
            return no.value
        if isinstance(no, ast.BinOp) and type(no.op) in _OPERACOES:
            esquerda, direita = visitar(no.left), visitar(no.right)
            if isinstance(no.op, ast.Pow) and (abs(direita) > 100 or abs(esquerda) > 1e6):
                raise ErroFerramenta("potencia")
            return _OPERACOES[type(no.op)](esquerda, direita)
        if isinstance(no, ast.UnaryOp) and type(no.op) in _OPERACOES:
            return _OPERACOES[type(no.op)](visitar(no.operand))
        raise ErroFerramenta("operadores")

    try:
        resultado = visitar(ast.parse(expressao.strip(), mode="eval").body)
    except (SyntaxError, ValueError, RecursionError) as erro:
        raise ErroFerramenta("expressao") from erro
    except ZeroDivisionError as erro:
        raise ErroFerramenta("zero") from erro
    except OverflowError as erro:
        raise ErroFerramenta("resultado_grande") from erro
    if isinstance(resultado, complex):
        raise ErroFerramenta("complexo")
    return resultado


# --- Navegação -------------------------------------------------------------


def validar_url(url: str) -> None:
    """Bloqueia endereços internos, para o agente não alcançar a rede local (SSRF)."""
    partes = urlsplit(url)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise ErroFerramenta("esquema")
    try:
        enderecos = socket.getaddrinfo(partes.hostname, None)
    except (socket.gaierror, UnicodeError) as erro:
        raise ErroFerramenta("dominio") from erro
    for *_, destino in enderecos:
        if not ipaddress.ip_address(destino[0].split("%")[0]).is_global:
            raise ErroFerramenta("rede_interna")


def _baixar(cliente: httpx.Client, url: str, validar: Callable[[str], None]) -> tuple[str, str]:
    """Baixa uma página validando cada redirecionamento e limitando o tamanho."""
    for _ in range(LIMITE_REDIRECIONAMENTOS):
        validar(url)
        with cliente.stream("GET", url, headers=CABECALHOS, follow_redirects=False) as resposta:
            if resposta.has_redirect_location:
                url = urljoin(url, resposta.headers["location"])
                continue
            resposta.raise_for_status()
            tipo = resposta.headers.get("content-type", "")
            if "html" not in tipo and "text/" not in tipo:
                raise ErroFerramenta("tipo_conteudo", tipo=tipo or "?")
            corpo = bytearray()
            for parte in resposta.iter_bytes():
                corpo += parte
                if len(corpo) > LIMITE_BYTES:
                    raise ErroFerramenta("pagina_grande")
            return url, corpo.decode(resposta.encoding or "utf-8", errors="replace")
    raise ErroFerramenta("redirecionamentos")


# --- Registro --------------------------------------------------------------


def criar_ferramentas(
    cliente: httpx.Client,
    validar: Callable[[str], None] = validar_url,
    idioma: str = "pt",
) -> list[BaseTool]:
    segura = _segura(idioma)
    t = functools.partial(traduzir, idioma)

    def json(url: str, **parametros):
        resposta = cliente.get(url, params=parametros, headers=CABECALHOS)
        resposta.raise_for_status()
        return resposta.json()

    @tool
    @segura
    def calcular(expressao: str) -> str:
        """Calcula uma expressão aritmética, por exemplo "(1200 * 0.15) + 80"."""
        return str(avaliar_expressao(expressao))

    @tool
    @segura
    def pesquisar_wikipedia(consulta: str) -> str:
        """Pesquisa artigos na Wikipédia e devolve títulos, resumos e links."""
        dados = json(
            f"https://{idioma}.wikipedia.org/w/api.php",
            action="query",
            list="search",
            srsearch=consulta,
            srlimit=5,
            format="json",
        )
        achados = dados.get("query", {}).get("search", [])
        if not achados:
            return t("sem_artigos")
        linhas = []
        for item in achados:
            resumo = BeautifulSoup(item["snippet"], "html.parser").get_text()
            link = f"https://{idioma}.wikipedia.org/?curid={item['pageid']}"
            linhas.append(f"- {item['title']}: {resumo} ({link})")
        return "\n".join(linhas)

    @tool
    @segura
    def ler_pagina(url: str, state: Annotated[dict, InjectedState]) -> str:
        """Abre um link enviado pela pessoa ou um artigo da Wikipédia e devolve texto e links."""
        # O estado vem do LangGraph: o modelo não o vê nem consegue preenchê-lo.
        if not permitido(url, state["messages"]):
            raise ErroFerramenta("link_bloqueado")
        final, html = _baixar(cliente, url, validar)
        sopa = BeautifulSoup(html, "html.parser")
        for tag in sopa(["script", "style", "nav", "footer", "noscript"]):
            tag.decompose()
        titulo = sopa.title.get_text(strip=True) if sopa.title else final
        texto = re.sub(r"\s*\n\s*", "\n", sopa.get_text("\n", strip=True))[:LIMITE_TEXTO]
        links = []
        for ancora in sopa.find_all("a", href=True):
            destino = urljoin(final, ancora["href"])
            if destino.startswith("http") and ancora.get_text(strip=True):
                links.append(f"- {ancora.get_text(strip=True)[:80]}: {destino}")
            if len(links) == 15:
                break
        return t("pagina", titulo=titulo, url=final, texto=texto, links="\n".join(links))

    @tool
    @segura
    def consultar_cep(cep: str) -> str:
        """Consulta o endereço de um CEP brasileiro."""
        digitos = re.sub(r"\D", "", cep)
        if len(digitos) != 8:
            raise ErroFerramenta("cep_digitos")
        dados = json(f"https://viacep.com.br/ws/{digitos}/json/")
        if dados.get("erro"):
            raise ErroFerramenta("cep")
        campos = ("logradouro", "bairro", "localidade", "uf")
        return ", ".join(dados[campo] for campo in campos if dados.get(campo))

    @tool
    @segura
    def converter_moeda(valor: float, origem: str, destino: str) -> str:
        """Converte valores entre moedas (códigos ISO, como USD e BRL) com a cotação do dia."""
        origem, destino = origem.upper().strip(), destino.upper().strip()
        if origem == destino:
            return f"{valor:.2f} {destino}"
        dados = json("https://api.frankfurter.dev/v1/latest", base=origem, symbols=destino)
        taxa = dados.get("rates", {}).get(destino)
        if taxa is None:
            raise ErroFerramenta("moeda")
        return f"{valor:.2f} {origem} = {valor * taxa:.2f} {destino} " + t(
            "taxa", taxa=taxa, data=dados["date"]
        )

    @tool
    @segura
    def previsao_tempo(cidade: str) -> str:
        """Informa o tempo agora e a previsão de 3 dias para uma cidade."""
        locais = json(
            "https://geocoding-api.open-meteo.com/v1/search", name=cidade, count=1, language=idioma
        ).get("results")
        if not locais:
            raise ErroFerramenta("cidade")
        local = locais[0]
        dados = json(
            "https://api.open-meteo.com/v1/forecast",
            latitude=local["latitude"],
            longitude=local["longitude"],
            current="temperature_2m",
            daily="temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            forecast_days=3,
            timezone="auto",
        )
        diario = dados["daily"]
        linhas = [
            t(
                "agora",
                cidade=local["name"],
                pais=local.get("country", ""),
                graus=dados["current"]["temperature_2m"],
            )
        ]
        for dia, minima, maxima, chuva in zip(
            diario["time"],
            diario["temperature_2m_min"],
            diario["temperature_2m_max"],
            diario["precipitation_probability_max"],
            strict=True,
        ):
            linhas.append(t("dia", dia=dia, minima=minima, maxima=maxima, chuva=chuva))
        return "\n".join(linhas)

    return [
        calcular,
        pesquisar_wikipedia,
        ler_pagina,
        consultar_cep,
        converter_moeda,
        previsao_tempo,
    ]
