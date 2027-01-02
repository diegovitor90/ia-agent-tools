# Agente de IA com ferramentas

[English](README.en.md) · **Português**

Agente autônomo que divide uma tarefa em etapas, navega na web, chama APIs públicas e usa os resultados para decidir o próximo passo. Feito com LangChain e OpenAI.

```mermaid
flowchart LR
    U[Tarefa] --> M[Modelo]
    M -->|escolhe ferramenta| F[Ferramentas]
    F -->|resultado ou erro| M
    M -->|terminou| R[Resposta com fontes]
```

## Ferramentas

| Ferramenta | O que faz | Fonte |
| --- | --- | --- |
| `pesquisar_wikipedia` | Busca artigos, em português ou inglês | Wikipédia |
| `ler_pagina` | Abre um link que você enviou, ou um artigo da Wikipédia, e extrai texto e links | Web pública |
| `consultar_cep` | Endereço de um CEP | ViaCEP |
| `converter_moeda` | Conversão com cotação do dia | Frankfurter |
| `previsao_tempo` | Tempo atual e previsão de 3 dias | Open-Meteo |
| `calcular` | Aritmética | Local |

Só a OpenAI exige chave.

## Como rodar

Requer Python 3.11 ou mais novo.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # coloque sua OPENAI_API_KEY
python -m agente "Quanto são 250 dólares em reais, com 6% de taxa?"
```

Para usar em inglês, acrescente `--idioma en` ou defina `IDIOMA=en` no `.env`. As respostas, as mensagens e a Wikipédia consultada mudam de idioma.

Sem tarefa, `python -m agente` abre uma conversa com memória. O terminal mostra cada ferramenta chamada e o que ela devolveu.

## Decisões de projeto

- **Limite de chamadas:** o agente para depois de 12 chamadas ao modelo por pergunta, o que evita laços infinitos e custo sem controle.
- **Erros viram texto:** quando uma API falha, o modelo recebe a mensagem e pode tentar outro caminho.
- **Proteção contra SSRF:** `ler_pagina` recusa endereços de rede interna e verifica de novo a cada redirecionamento.
- **Sem `eval()`:** a calculadora percorre a árvore sintática e só aceita aritmética.

## Testes

```bash
pip install -r requirements-dev.txt
pytest
```

Os testes rodam sem internet e sem chave: a web é simulada e o modelo segue um roteiro. Eles verificam o encadeamento das ferramentas, não a qualidade das respostas do modelo real.

## Segurança

**Protegido**

- **Vazamento por link:** o agente só abre links que a pessoa enviou ou artigos da Wikipédia. Se uma página maliciosa mandar abrir `site-ruim.com/?dados=...`, o código bloqueia, mesmo que o modelo obedeça.
- **Rede interna:** endereços locais são recusados, inclusive depois de um redirecionamento.
- **Poucos poderes:** nenhuma ferramenta executa código, grava arquivos, compra ou envia mensagens.
- **Bibliotecas:** toda semana o GitHub procura falhas conhecidas e abre uma issue se achar alguma.

**Risco que continua**

- **Prompt injection:** uma página ainda pode influenciar o texto da resposta. Confira antes de clicar em links que o agente mostrar.
- **Serviços consultados:** o que o modelo escreve numa busca chega à Wikipédia, ao ViaCEP, ao Frankfurter ou ao Open-Meteo. A conversa vai para a OpenAI.

## Limitações

- Páginas que dependem de JavaScript não são renderizadas.
- A validação de endereço acontece antes da conexão. Em produção, bloqueie também a rede interna no firewall, para cobrir ataques de DNS rebinding.
- A memória da conversa some quando o programa fecha.

## Licença

[MIT](LICENSE): você pode usar, modificar e distribuir o código, desde que mantenha o aviso de autoria.
