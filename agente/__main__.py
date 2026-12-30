"""Uso: python -m agente "sua tarefa"   (sem argumento, abre uma conversa)."""

import os
import sys

from dotenv import load_dotenv

from .nucleo import criar_agente, executar


def mostrar(agente, pergunta: str) -> None:
    for evento in executar(agente, pergunta):
        if evento.tipo == "chamada":
            print(f"  → {evento.ferramenta} {evento.conteudo}")
        elif evento.tipo == "resultado":
            print(f"  ← {evento.conteudo[:160].replace(chr(10), ' ')}")
        else:
            print(f"\n{evento.conteudo}\n")


def main() -> None:
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        sys.exit("Defina OPENAI_API_KEY no arquivo .env (veja .env.example).")
    agente = criar_agente()
    if len(sys.argv) > 1:
        mostrar(agente, " ".join(sys.argv[1:]))
        return
    print("Converse com o agente. Digite 'sair' para encerrar.")
    while True:
        try:
            pergunta = input("você> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if pergunta.lower() == "sair":
            break
        if pergunta:
            mostrar(agente, pergunta)


if __name__ == "__main__":
    main()
