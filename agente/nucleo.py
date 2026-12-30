"""Montagem e execução do agente."""

import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

import httpx
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from .ferramentas import criar_ferramentas
from .idiomas import traduzir

MODELO_PADRAO = "gpt-6-luna"


@dataclass(frozen=True)
class Evento:
    tipo: str  # "chamada", "resultado" ou "resposta"
    conteudo: str
    ferramenta: str | None = None


def modelo_openai() -> BaseChatModel:
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", MODELO_PADRAO),
        use_responses_api=True,
        timeout=60,
        max_retries=2,
    )


def criar_agente(
    modelo: BaseChatModel | None = None,
    cliente: httpx.Client | None = None,
    max_chamadas: int = 12,
    idioma: str = "pt",
    **opcoes_ferramentas,
):
    cliente = cliente or httpx.Client(timeout=15)
    return create_agent(
        modelo or modelo_openai(),
        criar_ferramentas(cliente, idioma=idioma, **opcoes_ferramentas),
        system_prompt=traduzir(idioma, "instrucoes", hoje=date.today().isoformat()),
        # Impede laços infinitos e limita o custo de cada pergunta.
        middleware=[ModelCallLimitMiddleware(run_limit=max_chamadas)],
        checkpointer=InMemorySaver(),
    )


def executar(agente, pergunta: str, conversa: str = "padrao") -> Iterator[Evento]:
    """Roda o agente e emite cada etapa assim que ela acontece."""
    entrada = {"messages": [{"role": "user", "content": pergunta}]}
    config = {"configurable": {"thread_id": conversa}}
    for etapa in agente.stream(entrada, config, stream_mode="updates"):
        for atualizacao in etapa.values():
            for mensagem in (atualizacao or {}).get("messages", []):
                if isinstance(mensagem, ToolMessage):
                    yield Evento("resultado", str(mensagem.content), mensagem.name)
                elif isinstance(mensagem, AIMessage):
                    for chamada in mensagem.tool_calls:
                        yield Evento("chamada", str(chamada["args"]), chamada["name"])
                    if not mensagem.tool_calls and mensagem.text:
                        yield Evento("resposta", mensagem.text)
