"""Testa o grafo e a memória sem chamar um LLM de verdade (modelo falso roteirizado)."""

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr

from emporio_agent.graph import _sanear
from emporio_agent.service import Atendente


class LLMRoteirizado(BaseChatModel):
    respostas: list[AIMessage]
    _i: int = PrivateAttr(default=0)
    _recebidas: list = PrivateAttr(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "roteirizado"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self._recebidas.append(messages)
        msg = self.respostas[self._i % len(self.respostas)]
        self._i += 1
        return ChatResult(generations=[ChatGeneration(message=msg)])


def _roteiro():
    return LLMRoteirizado(
        respostas=[
            AIMessage(
                "",
                tool_calls=[
                    {"name": "buscar_produtos", "args": {"consulta": "Takamine GD20"}, "id": "c1"}
                ],
            ),
            AIMessage("O Takamine GD20 sai por R$ 2.199,00 e temos em estoque!"),
        ]
    )


def test_ciclo_agente_ferramenta_e_memoria(tmp_path):
    db = tmp_path / "conversas.sqlite"
    llm = _roteiro()
    r = Atendente(db_path=db, llm=llm).responder("s1", "Quanto custa o Takamine GD20?")

    assert r.texto.startswith("O Takamine GD20")
    assert [c.nome for c in r.ferramentas] == ["buscar_produtos"]
    assert "R$ 2.199,00" in r.ferramentas[0].resultado

    # System prompt é injetado a cada chamada, com a persona.
    primeira = llm._recebidas[0]
    assert isinstance(primeira[0], SystemMessage) and "Tom" in primeira[0].content

    # Histórico persiste em disco: outra instância enxerga a conversa.
    hist = Atendente(db_path=db, llm=_roteiro()).historico("s1")
    assert hist == [
        ("cliente", "Quanto custa o Takamine GD20?"),
        ("agente", "O Takamine GD20 sai por R$ 2.199,00 e temos em estoque!"),
    ]
    assert Atendente(db_path=db, llm=_roteiro()).historico("outra") == []


def test_sanear_remove_tool_call_sem_resposta():
    msgs = [
        HumanMessage("oi"),
        AIMessage("", tool_calls=[{"name": "x", "args": {}, "id": "a"}]),
        HumanMessage("alô?"),
        AIMessage("", tool_calls=[{"name": "x", "args": {}, "id": "b"}]),
        ToolMessage("ok", tool_call_id="b"),
    ]
    limpas = _sanear(msgs)
    assert [type(m).__name__ for m in limpas] == [
        "HumanMessage",
        "HumanMessage",
        "AIMessage",
        "ToolMessage",
    ]
