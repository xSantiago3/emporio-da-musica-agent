"""Grafo LangGraph do agente: agente (LLM) <-> ferramentas, com memória por thread_id.

START -> agente --(pediu ferramenta?)--> ferramentas -> agente -> ... -> END
"""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    SystemMessage,
    ToolMessage,
    trim_messages,
)
from langchain_core.messages.utils import count_tokens_approximately
from langchain_litellm import ChatLiteLLM
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from emporio_agent.config import Settings, agora, get_settings
from emporio_agent.prompts import montar_system_prompt
from emporio_agent.tools import TOOLS


def criar_llm(settings: Settings | None = None) -> BaseChatModel:
    import litellm

    # Descarta parâmetros que o modelo escolhido não aceita (ex.: temperature na família
    # GPT-5), em vez de falhar: é o que permite trocar de provedor só pelo .env.
    litellm.drop_params = True
    s = settings or get_settings()
    extras = {"reasoning_effort": s.llm_reasoning_effort} if s.llm_reasoning_effort else {}
    return ChatLiteLLM(
        model=s.llm_model,
        temperature=s.llm_temperature,
        max_tokens=s.llm_max_tokens,
        request_timeout=s.llm_timeout_s,
        max_retries=2,
        model_kwargs=extras,
    )


def _sanear(msgs: list[BaseMessage]) -> list[BaseMessage]:
    """Remove chamadas de ferramenta sem resposta (ex.: turno interrompido por erro).

    Provedores como OpenAI rejeitam o histórico se um tool_call não tiver o ToolMessage.
    """
    respondidas = {m.tool_call_id for m in msgs if isinstance(m, ToolMessage)}
    limpas: list[BaseMessage] = []
    for m in msgs:
        if isinstance(m, AIMessage) and m.tool_calls:
            if not all(tc["id"] in respondidas for tc in m.tool_calls):
                continue
        limpas.append(m)
    validos = {tc["id"] for m in limpas if isinstance(m, AIMessage) for tc in m.tool_calls}
    return [m for m in limpas if not isinstance(m, ToolMessage) or m.tool_call_id in validos]


def construir_grafo(
    checkpointer: BaseCheckpointSaver | None = None, llm: BaseChatModel | None = None
):
    settings = get_settings()
    llm_com_tools = (llm or criar_llm(settings)).bind_tools(TOOLS)

    def agente(state: MessagesState) -> dict:
        historico = trim_messages(
            _sanear(state["messages"]),
            strategy="last",
            token_counter=count_tokens_approximately,
            max_tokens=settings.history_max_tokens,
            start_on="human",
            include_system=False,
        )
        # O system prompt é montado a cada turno (data/hora e status da loja atualizados)
        # e não é salvo no histórico.
        mensagens = [SystemMessage(montar_system_prompt(agora())), *historico]
        return {"messages": [llm_com_tools.invoke(mensagens)]}

    g = StateGraph(MessagesState)
    g.add_node("agente", agente)
    g.add_node("ferramentas", ToolNode(TOOLS, handle_tool_errors=True))
    g.add_edge(START, "agente")
    g.add_conditional_edges("agente", tools_condition, {"tools": "ferramentas", END: END})
    g.add_edge("ferramentas", "agente")
    return g.compile(checkpointer=checkpointer)
