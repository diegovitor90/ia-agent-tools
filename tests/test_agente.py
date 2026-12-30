"""Testes sem rede e sem chave: a web é simulada e o modelo segue um roteiro."""

import httpx
import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from agente.ferramentas import ErroFerramenta, avaliar_expressao, criar_ferramentas, validar_url
from agente.idiomas import TEXTOS
from agente.nucleo import criar_agente, executar


class ModeloRoteirizado(BaseChatModel):
    respostas: list[AIMessage]
    vistas: list = []

    @property
    def _llm_type(self) -> str:
        return "roteirizado"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.vistas.append(messages)
        indice = min(len(self.vistas), len(self.respostas)) - 1
        mensagem = self.respostas[indice].model_copy(update={"id": f"m{len(self.vistas)}"})
        return ChatResult(generations=[ChatGeneration(message=mensagem)])


def chamada(nome: str, **args) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": nome, "args": args, "id": f"c-{nome}"}])


def web(pedido: httpx.Request) -> httpx.Response:
    host, caminho = pedido.url.host, pedido.url.path
    if host == "api.frankfurter.dev":
        return httpx.Response(200, json={"date": "2026-01-02", "rates": {"BRL": 5.0}})
    if host == "viacep.com.br":
        return httpx.Response(200, json={"localidade": "São Luís", "uf": "MA", "bairro": ""})
    if host == "en.wikipedia.org":
        achado = {"title": "Brazil", "snippet": "<b>Country</b>", "pageid": 7}
        return httpx.Response(200, json={"query": {"search": [achado]}})
    if caminho == "/redireciona":
        return httpx.Response(302, headers={"location": "http://interno.local/segredo"})
    if caminho == "/pdf":
        return httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF")
    if caminho == "/fora":
        return httpx.Response(503)
    html = "<title>Oi</title><script>x()</script><p>Texto útil</p><a href='/b'>Mais</a>"
    return httpx.Response(200, html=html)


def validador_falso(url: str) -> None:
    if "interno.local" in url:
        raise ErroFerramenta("rede_interna")


@pytest.fixture
def cliente():
    return httpx.Client(transport=httpx.MockTransport(web))


@pytest.fixture
def ferramentas(cliente):
    return {f.name: f for f in criar_ferramentas(cliente, validador_falso)}


@pytest.mark.parametrize(
    ("expressao", "esperado"), [("2 + 3 * 4", 14), ("-(10 / 4)", -2.5), ("2 ** 10", 1024)]
)
def test_calculadora(expressao, esperado):
    assert avaliar_expressao(expressao) == esperado


@pytest.mark.parametrize(
    "expressao", ["__import__('os')", "1/0", "9**9**9", "a+1", "", "True+1", "(-8)**0.5"]
)
def test_calculadora_recusa(expressao):
    with pytest.raises(ErroFerramenta):
        avaliar_expressao(expressao)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/",
        "http://[::1]/",
        "file:///etc/passwd",
    ],
)
def test_bloqueia_rede_interna(url):
    with pytest.raises(ErroFerramenta):
        validar_url(url)


def test_ler_pagina_limpa_html_e_resolve_links(ferramentas):
    texto = ferramentas["ler_pagina"].invoke({"url": "https://site.com/a"})
    assert "Texto útil" in texto and "x()" not in texto
    assert "https://site.com/b" in texto


@pytest.mark.parametrize(
    ("caminho", "trecho"),
    [("redireciona", "rede interna"), ("pdf", "não suportado"), ("fora", "503")],
)
def test_ler_pagina_devolve_erro_em_texto(ferramentas, caminho, trecho):
    resultado = ferramentas["ler_pagina"].invoke({"url": f"https://site.com/{caminho}"})
    assert resultado.startswith("ERRO") and trecho in resultado


def test_cep(ferramentas):
    assert ferramentas["consultar_cep"].invoke({"cep": "65000-000"}) == "São Luís, MA"
    assert ferramentas["consultar_cep"].invoke({"cep": "12"}).startswith("ERRO")


def test_agente_encadeia_ferramentas(cliente):
    modelo = ModeloRoteirizado(
        respostas=[
            chamada("converter_moeda", valor=100, origem="usd", destino="brl"),
            chamada("calcular", expressao="500 * 1.1"),
            AIMessage("São R$ 550,00."),
        ]
    )
    agente = criar_agente(modelo, cliente)
    eventos = list(executar(agente, "100 dólares em reais mais 10%"))
    assert [e.tipo for e in eventos] == [
        "chamada",
        "resultado",
        "chamada",
        "resultado",
        "resposta",
    ]
    assert "500.00 BRL" in eventos[1].conteudo
    assert eventos[-1].conteudo == "São R$ 550,00."
    # O modelo recebeu o resultado da primeira ferramenta antes de decidir a segunda.
    assert "500.00 BRL" in modelo.vistas[1][-1].content


def test_agente_para_no_limite(cliente):
    modelo = ModeloRoteirizado(respostas=[chamada("calcular", expressao="1+1")])
    list(executar(criar_agente(modelo, cliente, max_chamadas=3), "laço"))
    assert len(modelo.vistas) == 3


def test_agente_lembra_da_conversa(cliente):
    modelo = ModeloRoteirizado(respostas=[AIMessage("Oi, Ana!"), AIMessage("Ana.")])
    agente = criar_agente(modelo, cliente)
    list(executar(agente, "Meu nome é Ana"))
    list(executar(agente, "Qual é meu nome?"))
    assert any("Meu nome é Ana" in str(m.content) for m in modelo.vistas[1])


def test_idiomas_tem_os_mesmos_textos():
    assert TEXTOS["pt"].keys() == TEXTOS["en"].keys()


def test_ferramentas_em_ingles(cliente):
    f = {x.name: x for x in criar_ferramentas(cliente, validador_falso, "en")}
    assert f["calcular"].invoke({"expressao": "1/0"}) == "ERROR: division by zero."
    assert "https://en.wikipedia.org/?curid=7" in f["pesquisar_wikipedia"].invoke(
        {"consulta": "Brazil"}
    )
    assert f["ler_pagina"].invoke({"url": "https://site.com/pdf"}).startswith("ERROR: unsupported")
    texto = f["converter_moeda"].invoke({"valor": 1, "origem": "USD", "destino": "BRL"})
    assert texto == "1.00 USD = 5.00 BRL (rate 5.0, as of 2026-01-02)"


def test_agente_recebe_instrucoes_em_ingles(cliente):
    modelo = ModeloRoteirizado(respostas=[AIMessage("Hi")])
    list(executar(criar_agente(modelo, cliente, idioma="en"), "hello"))
    assert "Answer in English" in modelo.vistas[0][0].content
