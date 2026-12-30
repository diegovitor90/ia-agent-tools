"""Uso / usage: python -m agente [--idioma pt|en] ["tarefa / task"]"""

import argparse
import os
import sys

from dotenv import load_dotenv

from .idiomas import IDIOMAS, traduzir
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
    analisador = argparse.ArgumentParser(prog="agente", description=__doc__)
    analisador.add_argument(
        "--idioma", "--lang", choices=IDIOMAS, default=os.getenv("IDIOMA") or "pt"
    )
    analisador.add_argument("tarefa", nargs="*")
    args = analisador.parse_args()
    if args.idioma not in IDIOMAS:
        analisador.error("IDIOMA: pt | en")
    if not os.getenv("OPENAI_API_KEY"):
        sys.exit(traduzir(args.idioma, "sem_chave"))
    agente = criar_agente(idioma=args.idioma)
    if args.tarefa:
        mostrar(agente, " ".join(args.tarefa))
        return
    print(traduzir(args.idioma, "boas_vindas"))
    while True:
        try:
            pergunta = input(traduzir(args.idioma, "voce")).strip()
        except (EOFError, KeyboardInterrupt):
            break
        if pergunta.lower() in ("sair", "exit"):
            break
        if pergunta:
            mostrar(agente, pergunta)


if __name__ == "__main__":
    main()
