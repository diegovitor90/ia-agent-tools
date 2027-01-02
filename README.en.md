# AI agent with tools

**English** · [Português](README.md)

An autonomous agent that breaks a task into steps, browses the web, calls public APIs and uses the results to decide what to do next. Built with LangChain and OpenAI. It works in Portuguese and English.

```mermaid
flowchart LR
    U[Task] --> M[Model]
    M -->|picks a tool| F[Tools]
    F -->|result or error| M
    M -->|done| R[Answer with sources]
```

## Tools

| Tool | What it does | Source |
| --- | --- | --- |
| `pesquisar_wikipedia` | Searches articles in Portuguese or English | Wikipedia |
| `ler_pagina` | Opens a link you sent, or a Wikipedia article, and extracts text and links | Public web |
| `consultar_cep` | Address for a Brazilian postal code | ViaCEP |
| `converter_moeda` | Currency conversion at the daily rate | Frankfurter |
| `previsao_tempo` | Current weather and 3-day forecast | Open-Meteo |
| `calcular` | Arithmetic | Local |

Only OpenAI requires a key. Names in the code are in Portuguese.

## Getting started

Requires Python 3.11 or later.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # add your OPENAI_API_KEY
python -m agente --lang en "How much is 250 US dollars in reais, with a 6% fee?"
```

Without a task, `python -m agente --lang en` starts a conversation with memory. To make English the default, set `IDIOMA=en` in `.env`. The terminal shows each tool call and what it returned.

## Design decisions

- **Call limit:** the agent stops after 12 model calls per question, which prevents infinite loops and runaway cost.
- **Errors become text:** when an API fails, the model gets the message and can try another way.
- **SSRF protection:** `ler_pagina` refuses internal network addresses and checks again on every redirect.
- **No `eval()`:** the calculator walks the syntax tree and accepts only arithmetic.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests need no internet and no key: the web is simulated and the model follows a script. They check how tools are chained, not the quality of the real model's answers.

## Security

**Protected**

- **Leaks through links:** the agent only opens links sent by the person or Wikipedia articles. If a malicious page tells it to open `bad-site.com/?data=...`, the code blocks it, even if the model obeys.
- **Internal network:** local addresses are refused, including after a redirect.
- **Few powers:** no tool runs code, writes files, buys anything or sends messages.
- **Libraries:** every week GitHub checks for known flaws and opens an issue if it finds any.

**Remaining risk**

- **Prompt injection:** a page can still influence the text of the answer. Check before clicking links the agent shows.
- **Services used:** whatever the model writes in a lookup reaches Wikipedia, ViaCEP, Frankfurter or Open-Meteo. The conversation goes to OpenAI.

## Limitations

- Pages that depend on JavaScript are not rendered.
- Addresses are checked before the connection is made. In production, also block the internal network at the firewall to cover DNS rebinding attacks.
- The conversation memory is lost when the program closes.

## License

[MIT](LICENSE): you may use, modify and distribute the code as long as you keep the copyright notice.
