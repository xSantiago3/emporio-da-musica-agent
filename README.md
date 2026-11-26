# 🎸 Empório da Música — agente de atendimento

Protótipo de um agente de atendimento por mensagens de texto para a **Empório da Música**, loja (fictícia) de instrumentos musicais em Campo Grande/MS. Desafio técnico de AI Engineer da Artefact.

O agente, apresentado ao cliente como **Tom**, atende no tom de voz definido pelo manual da loja ("informal mas profissional, como um amigo que entende de música"). Ele decide sozinho quando precisa **consultar dados** (catálogo, estoque, promoções, pedidos) e quando precisa **consultar políticas** (trocas, horários, pagamento, frete, garantia). Também lida com perguntas fora do escopo, pedidos de acessórios (que a loja não vende) e tentativas de obter dados de outros clientes.

**Stack:** Python 3.12 · LangGraph · LiteLLM (qualquer provedor; padrão `openai/gpt-5.4-mini`) · pandas · BM25 · SQLite · Rich (CLI) · Streamlit (web)

## Sumário

1. [Como rodar](#como-rodar)
2. [Arquitetura](#arquitetura)
3. [Decisões técnicas](#decisões-técnicas)
4. [Tratamento dos dados e suposições](#tratamento-dos-dados-e-suposições)
5. [Testes e avaliação](#testes-e-avaliação)
6. [Exemplos de conversa](#exemplos-de-conversa)
7. [Limitações e próximos passos](#limitações-e-próximos-passos)
8. [Uso de assistentes de código](#uso-de-assistentes-de-código)
9. [Estrutura do repositório](#estrutura-do-repositório)

---

## Como rodar

**Pré-requisitos:** [uv](https://docs.astral.sh/uv/getting-started/installation/) (ele baixa o Python 3.12 sozinho) e uma chave de API de algum provedor de LLM.

```bash
git clone https://github.com/xSantiago3/emporio-da-musica-agent.git
cd emporio-da-musica-agent
uv sync                      # cria o ambiente e instala as dependências
cp .env.example .env         # no Windows: copy .env.example .env
# edite o .env e preencha OPENAI_API_KEY (ou troque de provedor, veja abaixo)
```

| Comando | O que faz |
|---|---|
| `uv run emporio chat` | Chat no terminal. `--debug` mostra cada ferramenta chamada e o que ela retornou; `--sessao <id>` retoma uma conversa salva. Comandos: `/novo`, `/sair`. |
| `uv run emporio ui` | Interface web (Streamlit) em http://localhost:8501, com sugestões de perguntas e um painel das consultas ao sistema. |
| `uv run emporio dados` | Relatório de qualidade dos dados: o que foi encontrado nos CSVs e como foi tratado. |
| `uv run pytest` | Testes automatizados (não precisam de chave de API). |
| `uv run python evals/run_evals.py` | Avaliação com o LLM real (20 casos), gera `evals/resultados.md`. |
| `uv run python scripts/gerar_conversas.py` | Regenera os exemplos em `conversas/`. |

Sem uv (Python 3.11 a 3.13): `python -m venv .venv`, ative o ambiente, `pip install -e .` e use `emporio chat` diretamente.

### Trocando de provedor de LLM

O modelo é escolhido só pelo `.env`, via [LiteLLM](https://docs.litellm.ai/docs/providers). Exemplos:

| Provedor | `LLM_MODEL` | Chave |
|---|---|---|
| OpenAI (padrão, usado nos exemplos) | `openai/gpt-5.4-mini` | `OPENAI_API_KEY` |
| Anthropic | `anthropic/claude-haiku-5-5` | `ANTHROPIC_API_KEY` |
| Google Gemini (tem nível gratuito) | `gemini/gemini-2.5-flash` | `GEMINI_API_KEY` |
| Groq (tem nível gratuito) | `groq/llama-3.3-70b-versatile` | `GROQ_API_KEY` |
| Azure OpenAI | `azure/<deployment>` | `AZURE_API_KEY`, `AZURE_API_BASE`, `AZURE_API_VERSION` |
| Local (Ollama) | `ollama_chat/qwen2.5:7b` | — |

Outras variáveis opcionais: `LLM_REASONING_EFFORT` (o `.env.example` usa `low`, bom para a latência dos GPT-5.x), `LLM_TEMPERATURE`, e `EMPORIO_DATA_REFERENCIA` / `EMPORIO_HORA_REFERENCIA`, que simulam "hoje" (veja [suposições](#tratamento-dos-dados-e-suposições)).

> **Nota (Windows):** a primeira inicialização pode levar de 15 a 40 s. O pacote `litellm` é grande e o antivírus inspeciona os arquivos no primeiro import. Depois disso, cada resposta leva poucos segundos.

---

## Arquitetura

```mermaid
flowchart LR
    C([Cliente]) -->|mensagem| I[CLI / Streamlit]
    I --> S[service.Atendente]
    S --> A
    subgraph G [LangGraph]
        A[agente<br/>LLM via LiteLLM] -->|tool_calls| T[ferramentas<br/>ToolNode]
        T -->|resultados| A
    end
    A -->|resposta final| S
    G <-.->|histórico por sessão| CK[(SQLite<br/>checkpoints)]
    T --> D[(CSVs<br/>catálogo · promoções<br/>pedidos · clientes)]
    T --> P[(Manual de políticas<br/>seções + BM25)]
    T --> E[(atendimentos_humanos.jsonl)]
```

A cada mensagem, o nó **agente** recebe o system prompt (persona, regras, data/hora e status da loja) e o histórico da sessão. Ele responde direto ou pede uma ou mais ferramentas. O **ToolNode** executa as ferramentas, e o ciclo se repete até sair uma resposta final, com limite de passos por mensagem.

| Ferramenta | Fonte | Quando o agente usa |
|---|---|---|
| `buscar_produtos` | products + categories + promotions | Preço, disponibilidade, opções por categoria, faixa de preço, tipo de corda, eletroacústico |
| `obter_produto` | idem | Detalhes, promoções encerradas e **alternativas** quando o item está indisponível ou descontinuado |
| `listar_promocoes` | promotions | "Tem promoção?" (só o que está ativo no sistema vale) |
| `calcular_condicoes_compra` | produto + regras do manual | PIX, parcelamento, combinação de formas de pagamento e frete, calculados em Python |
| `consultar_pedido` | orders + order_items + customers | Status, rastreio, itens e **prazos** (arrependimento, troca, garantia), após verificar a identidade |
| `buscar_politicas` | manual em PDF | Horários, endereço, pagamento, trocas, frete, garantia, LGPD etc. |
| `registrar_atendimento_humano` | grava em JSONL | Reclamações, atrasos, devoluções e dúvidas que o manual não cobre: gera protocolo e informa o prazo de retorno |

---

## Decisões técnicas

### 1. Abordagem: function calling com ferramentas determinísticas — "o LLM decide, o Python calcula"

O agente segue o padrão ReAct sobre *function calling* nativo. O LLM escolhe **qual** ferramenta chamar e **com quais argumentos**. Tudo o que é fato ou conta (preço, estoque, PIX, parcelas, frete, dias desde a compra, se o prazo de troca venceu) é calculado em Python e volta para o LLM já formatado (`"R$ 2.089,05"`, `"prazo encerrado"`). O manual exige "nunca fornecer informações sobre preços, estoque ou prazos sem consultar o sistema", e LLMs erram aritmética e datas com frequência suficiente para isso virar "propaganda enganosa". As regras numéricas do manual ficam centralizadas em [`regras.py`](src/emporio_agent/regras.py), com a seção de origem citada em cada constante.

**Por que não um agente de SQL (text-to-SQL):** com 65 produtos e 20 pedidos, ferramentas tipadas (categoria como `enum`, faixa de preço, tipo de corda) são mais previsíveis, não abrem espaço para consultas arbitrárias nos dados de clientes e são fáceis de testar. Text-to-SQL faria sentido com um catálogo grande e perguntas analíticas, que não é o caso de um atendimento.

### 2. Orquestração: LangGraph

Montei o grafo explicitamente (`agente` ⇄ `ToolNode` com `tools_condition`) em vez de usar um agente pronto, para ter controle e visibilidade do ciclo:
- **memória por sessão** com o checkpointer SQLite (`thread_id` = id da conversa), que sobrevive a reinícios;
- `recursion_limit` por mensagem, para não entrar em loop de ferramentas;
- um ponto claro para evoluir: nó de guardrail, aprovação humana antes de ações sensíveis, roteamento para atendente.

O LangGraph tem mais abstração que um loop escrito à mão, mas o grafo continua pequeno ([`graph.py`](src/emporio_agent/graph.py)) e ganha persistência e controle de fluxo prontos.

### 3. Modelo e provedor: LiteLLM, com `gpt-5.4-mini` como padrão

A integração via LiteLLM (`ChatLiteLLM`) deixa o projeto **agnóstico de provedor**: quem for avaliar roda com a chave que tiver, trocando só `LLM_MODEL`. O `drop_params` do LiteLLM descarta parâmetros que o modelo escolhido não aceita (ex.: `temperature` na família GPT-5), então a troca não quebra o código.

O padrão é o `openai/gpt-5.4-mini`: bom em *tool calling* com várias ferramentas, latência baixa com `reasoning_effort=low` e custo baixo para um atendimento de alto volume. Os exemplos e os evals foram gerados com ele.

### 4. Retrieval das políticas: seções do manual + BM25

- O PDF é lido com `pypdf` em modo *layout* (preserva as tabelas como `coluna | coluna`) e dividido pela **numeração das seções** (1, 1.2, 4.1…). A lista numerada do "Fluxo de Atendimento" não é confundida com título de seção.
- A busca é **BM25** sobre título + texto de cada seção, com um pequeno dicionário que traduz o vocabulário do cliente para o do manual ("devolver" → "arrependimento", "quebrou" → "defeito/garantia").
- A descrição da ferramenta lista todas as seções, e ela aceita `secoes=["4.1"]` para buscar direto.

**Alternativas consideradas:** (a) colocar o manual inteiro no prompt (~3 mil tokens). Funcionaria hoje, mas apagaria a distinção "dados × políticas" que o desafio pede, custaria tokens em todo turno e não escala se o manual crescer. (b) Embeddings: o LiteLLM agnóstico não garante modelo de embedding em todo provedor (a Anthropic não tem, por exemplo), e para ~25 seções bem tituladas a busca lexical acerta as perguntas dos testes. Com um corpus maior, o próximo passo seria busca híbrida (BM25 + embeddings) com reranker.

### 5. Estratégia de prompt

- **Persona e tom** tirados do §7.1 do manual. Mensagens curtas no estilo WhatsApp, no máximo 1 emoji.
- **Guia explícito de roteamento** ("produtos/preço → `buscar_produtos`; regras → `buscar_politicas`; pedido → `consultar_pedido`…"), reforçado pelas descrições das ferramentas, que têm exemplos de argumentos.
- **Regras numeradas que espelham o manual:** promoções com preço original + %, PIX não cumulativo, alternativas para item sem estoque, acessórios redirecionados, LGPD, não inventar.
- **Contexto dinâmico a cada turno:** data/hora de Campo Grande, se a loja está aberta e quando reabre (com feriados nacionais/MS), e os contatos oficiais. O system prompt não é salvo no histórico, então está sempre atualizado.
- **Resistência a prompt injection:** além da regra no prompt, o que protege de fato é o código. `consultar_pedido` só retorna dados se o contato bater com o dono do pedido, e a mensagem de erro não revela se o pedido de outra pessoa existe.

### 6. Persistência do histórico

Faz sentido para atendimento: o cliente volta depois e o contexto continua lá ("e o frete *desse*?"). O histórico fica no SQLite (`data/processed/conversas.sqlite`) por sessão. Antes de cada chamada ao LLM ele é cortado por orçamento de tokens (`trim_messages`), sempre começando numa mensagem do cliente, e chamadas de ferramenta sem resposta (ex.: turno interrompido por erro) são removidas para o provedor não rejeitar o histórico.

### 7. Interfaces

O núcleo fica em [`service.Atendente`](src/emporio_agent/service.py) (`responder(sessao, texto)`). CLI, Streamlit, evals e o gerador de exemplos usam esse mesmo núcleo. Uma integração com WhatsApp seria só mais um adaptador: webhook → `responder`.

---

## Tratamento dos dados e suposições

`uv run emporio dados` mostra este relatório gerado a partir dos próprios CSVs.

| Achado | Decisão |
|---|---|
| As descrições dos ids **135, 136, 137, 139, 140, 142 e 144** (baixos, baterias, teclados) falam de outro produto (ex.: "Music Man Bass 1X" descrito como "Fender Jazz Bass"; teclado "Korg" descrito como "Roland de 88 teclas") | Detecção automática: a marca/família citada na descrição não bate com a do nome. A descrição é omitida para o LLM, com um aviso, e valem nome, preço, estoque e specs |
| `status` com três valores; id **136** está descontinuado com 13 unidades em estoque; id **130** está "em breve" com 2; id **96** está ativo com estoque 0 | **À venda = `active` e estoque > 0.** O status prevalece sobre o estoque |
| Categorias de **sopros e cordas orquestrais sem nenhum produto** (o manual fala em "mais de 300 instrumentos") | O agente informa que no momento não há modelos dessas categorias |
| Promoções sem datas, só `is_active`; produtos com várias promoções (93, 96, 99) | Só vale `is_active = 1` (produtos 90, 94, 121, 127). As inativas viram "promoções encerradas", informadas com transparência (§7.3) |
| O manual cita campanhas (ex.: Black Friday "15% a 30% em todo o catálogo") | O sistema é a fonte da verdade: o agente não promete desconto que não está ativo nos dados |
| Os pedidos **3** e **20** têm total diferente da soma dos itens | Vale o `total_brl` (valor cobrado). Pode ter havido desconto, que não é recalculado |
| Pedidos sem data real de entrega, só `estimated_delivery` | A previsão é usada como data de recebimento nos prazos de 7/90 dias, e o agente avisa que é estimativa |
| Pedidos não informam o canal (loja física × online), e o arrependimento (§4.1) vale só para compras online | Todos os pedidos têm entrega/rastreio, então são tratados como online |
| Clientes **11 e 43** têm o mesmo e-mail | Se o contato casar com mais de um cadastro, o agente pede o telefone |
| Telefone: **(67) 3341-4444** (capa e tabela de dados da empresa) × WhatsApp (67) 3321-4500 (§7) | Usamos 3341-4444, que aparece duas vezes, inclusive na tabela oficial |
| E-mail com acento na tabela (`contato@empóriodamusica…`) | Usamos a grafia sem acento da capa, que é um domínio válido |
| Parcelamento: a tabela diz "até 12x, parcela mínima R$ 100"; o §3.1 detalha faixas | Vale o §3.1 (mais específico): até 3x com parcela ≥ R$ 50, 4x–6x ≥ R$ 80, 7x–12x ≥ R$ 100. "Sem valor mínimo (exceto abaixo de R$ 50)" foi lido como parcela mínima de R$ 50 |
| "Região metropolitana de Campo Grande" não é definida | Só o município de Campo Grande recebe a regra de frete local; as demais cidades seguem o §5.2 (valor calculado pelo CEP) |
| "Contrabaixos" na regra de frete especial | Interpretado como contrabaixo acústico (cordas orquestrais), não o baixo elétrico |
| Os pedidos vão de out/2025 a mar/2026 | `EMPORIO_DATA_REFERENCIA` permite simular "hoje". Sem ela vale a data real. Os exemplos e evals usam **25/03/2026**, para que prazos e atrasos façam sentido |

---

## Testes e avaliação

**Testes automatizados (`uv run pytest`, sem chave de API):** cobrem regras de disponibilidade e promoção, detecção de descrições inconsistentes, busca tolerante a acento, hífen e erro de digitação ("takamini gd-20" acha o Takamine GD20), filtros do catálogo, faixas de parcelamento, PIX não cumulativo, frete, verificação de identidade (inclusive pedido de outra pessoa e e-mail duplicado), cálculo de prazos, extração das seções do PDF, retrieval das políticas (a pergunta certa traz a seção certa), horário da loja com feriados e o ciclo do grafo com memória persistida, usando um LLM falso roteirizado.

**Evals com o LLM real (`evals/run_evals.py`):** 20 conversas que verificam se o agente **chamou a ferramenta certa**, se **não chamou** o que não devia (ex.: não consultar pedido para quem não se identificou) e se a resposta **contém / não contém** trechos-chave (preço correto, protocolo, nenhum dado de terceiros, nenhuma promessa de Black Friday). O resultado da última execução está em [`evals/resultados.md`](evals/resultados.md), com a resposta completa de cada caso.

| Execução | Casos aprovados | Roteamento correto | O que mudou em seguida |
|---|---|---|---|
| 1ª (prompt inicial) | 19/20 | 20/20 | Regras de devolução (pedir pedido + contato) e de dados de terceiros reescritas |
| 2ª | 20/20 | 20/20 | Busca passa a devolver alternativas; `protocolo_existente`; regra de horário |
| 3ª | 19/20 | 19/20 | O agente registrou uma reclamação sem consultar o pedido antes: virou regra explícita (casos ligados a pedido repetidos 3×, todos 3/3) |
| 4ª (final) | 20/20 | 20/20 | — |

A amostra é pequena e cada caso roda uma vez, então o número serve como teste de regressão, não como estimativa de acurácia (ver [limitações](#limitações-e-próximos-passos)).

---

## Exemplos de conversa

Gerados com o agente real por [`scripts/gerar_conversas.py`](scripts/gerar_conversas.py). Cada arquivo mostra as ferramentas chamadas e o que elas retornaram, em blocos recolhíveis.

| Arquivo | Cenário |
|---|---|
| [`01_catalogo_violoes.md`](conversas/01_catalogo_violoes.md) | Violões até R$ 1.000, indicação para iniciante e item sem estoque (alternativas) |
| [`02_preco_promocao_pagamento.md`](conversas/02_preco_promocao_pagamento.md) | Preço do Takamine GD20, parcelamento, PIX, promoção ativa (PIX não cumulativo) e frete |
| [`03_devolucao_arrependimento.md`](conversas/03_devolucao_arrependimento.md) | **Não trivial:** arrependimento com pedido em trânsito e atrasado: identificação, consulta em tempo real, §4.1 e protocolo para a equipe |
| [`04_defeito_garantia.md`](conversas/04_defeito_garantia.md) | **Não trivial:** defeito depois de 30 dias: troca na loja vencida (§4.2), mas garantia legal vigente (§8.1) |
| [`05_loja_escopo_seguranca.md`](conversas/05_loja_escopo_seguranca.md) | Endereço e horário com a loja fechada, acessórios, pergunta fora do escopo e prompt injection pedindo dados de outro cliente |

---

## Limitações e próximos passos

- **Identidade:** basta telefone ou e-mail para consultar pedidos. Em produção, o canal (WhatsApp) já autentica o número, e a verificação seria por ele ou por OTP.
- **Carrinho:** `calcular_condicoes_compra` trabalha com um produto (e quantidade) por vez. Faltam combinações de vários itens.
- **Frete fora de Campo Grande** não é calculado: precisaria da API dos Correios/Jadlog com CEP, peso e dimensões.
- **Calendário:** feriados nacionais e de MS estão cobertos. Feriados municipais e horários estendidos em datas especiais (Black Friday, Natal) não estão.
- **Retrieval lexical:** ótimo para um manual pequeno. Com mais documentos, o próximo passo é busca híbrida (BM25 + embeddings) com reranker e avaliação de recall.
- **Evals:** são 20 casos com checagens por regra e uma execução por caso. Com mais tempo eu ampliaria os casos, rodaria várias vezes para medir variância, adicionaria LLM-as-judge para tom de voz e fidelidade às políticas e compararia modelos e provedores (custo × qualidade × latência).
- **Testado com um provedor:** os testes de ponta a ponta foram feitos com OpenAI (`gpt-5.4-mini`). Os outros provedores devem funcionar via LiteLLM, mas não foram validados.
- **Atendimento humano:** hoje gera protocolo num arquivo JSONL. O próximo passo é integrar com um helpdesk e fazer o *handoff* da conversa.
- **Observabilidade:** faltam tracing (LangSmith/Langfuse), custo e latência por turno e alertas de falha de ferramenta.
- **UX:** streaming de tokens na interface e integração real com a WhatsApp Cloud API (webhook → `service.Atendente`).

---

## Uso de assistentes de código

Usei o **Claude Code** (app desktop, modelo Claude Opus) como par de programação durante todo o projeto. O fluxo foi:

1. **Entendimento:** pedi para o Claude ler o enunciado, o manual em PDF e os seis CSVs e listar o que importava para o agente. Foi nessa etapa que apareceram as inconsistências da tabela acima (descrições trocadas, telefones conflitantes, e-mail duplicado, totais divergentes), que viraram regras de tratamento e testes.
2. **Planejamento (plan mode):** antes de escrever código, o Claude montou um plano de arquitetura e me fez perguntas nos pontos de decisão. Eu escolhi LiteLLM (agnóstico de provedor), LangGraph, CLI + Streamlit e a forma de organizar os commits. O plano incluiu os contratos das ferramentas, as suposições e os cenários de exemplo, e só depois de eu aprovar a implementação começou.
3. **Implementação incremental:** uma etapa por vez (dados → políticas → ferramentas → grafo → interfaces → evals → exemplos → README), cada uma com testes e um commit próprio. Os números esperados nos testes (ex.: PIX do Takamine GD20 = R$ 2.089,05) foram conferidos contra os CSVs, não tirados do código.
4. **Validação com o LLM real:** rodamos os evals e lemos as conversas geradas, ajustando prompt e ferramentas a partir do que saiu errado:
   - na 1ª rodada de evals (19/20), o agente explicava a política de devolução sem pedir o número do pedido para checar o caso concreto; e, diante de um prompt injection, recusava mas sugeria "me passe o telefone do Pedro que eu verifico". As duas regras do prompt foram reescritas;
   - lendo as conversas, vi que o agente só *oferecia* alternativas para um item sem estoque em vez de sugeri-las (o §7.3 pede para sugerir), abria um segundo protocolo para o mesmo pedido e respondia "abre sábado das 9h às 13h" num sábado às 15h sem dizer que a loja já tinha fechado. A correção foi na ferramenta (a busca agora devolve as alternativas junto, qualquer que seja o filtro), num parâmetro novo (`protocolo_existente`, para complementar um caso) e no prompt;
   - numa rodada posterior, o agente registrou uma reclamação sem consultar o pedido antes (na rodada anterior, com o mesmo prompt, ele tinha consultado). Virou regra explícita, e repeti os casos ligados a pedido 3× cada para conferir a estabilidade;
   - os testes unitários pegaram problemas antes do LLM, como a busca por um modelo específico indisponível que devolvia só produtos "parecidos" e não o próprio item.
5. **Revisão:** revisei as decisões, os textos das conversas de exemplo e este README.

O ganho principal foi de velocidade na parte mecânica e na varredura dos dados. As decisões de arquitetura, os trade-offs e as interpretações das regras ambíguas foram discutidas e decididas por mim.

---

## Estrutura do repositório

```
├── data/raw/                     # CSVs e manual originais (data/processed/ é gerado e ignorado)
├── src/emporio_agent/
│   ├── config.py                 # configurações (.env), data/hora de referência
│   ├── regras.py                 # números do manual (PIX, parcelas, prazos, frete) com a seção de origem
│   ├── data/catalog.py           # catálogo: limpeza, disponibilidade, promoções, busca, alternativas
│   ├── data/orders.py            # pedidos/clientes: identidade, status, prazos
│   ├── data/policies.py          # PDF → seções → BM25
│   ├── store_hours.py            # aberto agora? próxima abertura (feriados BR/MS)
│   ├── pagamento.py              # PIX, parcelamento, frete
│   ├── tools.py                  # ferramentas expostas ao LLM
│   ├── prompts.py                # persona e regras
│   ├── graph.py                  # grafo LangGraph
│   ├── service.py                # Atendente: responder(), histórico, turnos
│   ├── cli.py                    # emporio chat | ui | dados
│   └── ui/streamlit_app.py       # interface web
├── tests/                        # pytest (offline)
├── evals/                        # avaliação com LLM real + resultados.md
├── scripts/gerar_conversas.py    # gera conversas/
└── conversas/                    # 5 exemplos de interação
```
