"""Fachada usada pelas interfaces (CLI, Streamlit, scripts): uma mensagem entra, uma resposta sai."""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphRecursionError

from emporio_agent.config import get_settings
from emporio_agent.graph import construir_grafo

log = logging.getLogger(__name__)

RECURSION_LIMIT = 12  # ~5 rodadas de ferramenta por mensagem do cliente
MSG_ERRO = (
    "Opa, tive um probleminha técnico aqui e não consegui concluir. Pode tentar de novo em "
    "instantes? Se preferir, fale com a equipe no (67) 3341-4444."
)


@dataclass
class ChamadaFerramenta:
    nome: str
    argumentos: dict
    resultado: str


@dataclass
class Resposta:
    texto: str
    ferramentas: list[ChamadaFerramenta] = field(default_factory=list)
    erro: str | None = None


def texto_da_mensagem(m: BaseMessage) -> str:
    if isinstance(m.content, str):
        return m.content
    partes = [p.get("text", "") if isinstance(p, dict) else str(p) for p in m.content]
    return "".join(partes)


def _extrair_ferramentas(novas: list[BaseMessage]) -> list[ChamadaFerramenta]:
    resultados = {m.tool_call_id: texto_da_mensagem(m) for m in novas if isinstance(m, ToolMessage)}
    chamadas = []
    for m in novas:
        if isinstance(m, AIMessage):
            for tc in m.tool_calls:
                chamadas.append(
                    ChamadaFerramenta(tc["name"], tc.get("args", {}), resultados.get(tc["id"], ""))
                )
    return chamadas


class Atendente:
    def __init__(self, db_path: Path | None = None, llm: BaseChatModel | None = None):
        settings = get_settings()
        db_path = db_path or settings.processed_dir / "conversas.sqlite"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self.checkpointer = SqliteSaver(self._conn)
        self.grafo = construir_grafo(self.checkpointer, llm)

    @staticmethod
    def nova_sessao() -> str:
        return uuid.uuid4().hex[:12]

    def _config(self, sessao: str) -> dict:
        return {"configurable": {"thread_id": sessao}, "recursion_limit": RECURSION_LIMIT}

    def mensagens(self, sessao: str) -> list[BaseMessage]:
        estado = self.grafo.get_state(self._config(sessao))
        return list(estado.values.get("messages", [])) if estado and estado.values else []

    def historico(self, sessao: str) -> list[tuple[str, str]]:
        """Pares (papel, texto) só com o que o cliente vê: mensagens humanas e respostas finais."""
        out = []
        for m in self.mensagens(sessao):
            if isinstance(m, HumanMessage):
                out.append(("cliente", texto_da_mensagem(m)))
            elif isinstance(m, AIMessage) and not m.tool_calls and texto_da_mensagem(m).strip():
                out.append(("agente", texto_da_mensagem(m)))
        return out

    def turnos(self, sessao: str) -> list[tuple[str, Resposta]]:
        """Conversa agrupada por turno: (mensagem do cliente, resposta + ferramentas usadas)."""
        out: list[tuple[str, Resposta]] = []
        bloco: list[BaseMessage] = []
        pergunta: str | None = None

        def fechar() -> None:
            if pergunta is None:
                return
            finais = [m for m in bloco if isinstance(m, AIMessage) and not m.tool_calls]
            texto = texto_da_mensagem(finais[-1]).strip() if finais else ""
            out.append((pergunta, Resposta(texto, _extrair_ferramentas(bloco))))

        for m in self.mensagens(sessao):
            if isinstance(m, HumanMessage):
                fechar()
                pergunta, bloco = texto_da_mensagem(m), []
            else:
                bloco.append(m)
        fechar()
        return out

    def responder(self, sessao: str, texto: str) -> Resposta:
        antes = len(self.mensagens(sessao))
        try:
            saida = self.grafo.invoke(
                {"messages": [HumanMessage(texto)]}, config=self._config(sessao)
            )
        except GraphRecursionError:
            log.warning("Limite de passos atingido na sessão %s", sessao)
            return Resposta(MSG_ERRO, erro="limite de passos do agente atingido")
        except Exception as e:  # erro de provedor (chave, rate limit, timeout...)
            log.exception("Falha ao chamar o agente")
            return Resposta(MSG_ERRO, erro=f"{type(e).__name__}: {e}")
        novas = saida["messages"][antes:]
        final = next(
            (m for m in reversed(novas) if isinstance(m, AIMessage) and not m.tool_calls), None
        )
        texto_final = texto_da_mensagem(final).strip() if final else ""
        return Resposta(texto_final or MSG_ERRO, _extrair_ferramentas(novas))


def resumo_args(args: dict) -> str:
    return json.dumps(args, ensure_ascii=False)


def chaves_faltando() -> list[str]:
    """Variáveis de ambiente que o provedor do LLM_MODEL exige e não estão definidas."""
    import litellm

    try:
        info = litellm.validate_environment(model=get_settings().llm_model)
    except Exception:  # provedor desconhecido pelo validador: deixa a chamada real reportar
        return []
    return list(info.get("missing_keys") or [])
