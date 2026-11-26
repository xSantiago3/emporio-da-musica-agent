"""Interface web simples do agente. Rode com: uv run emporio ui"""

from __future__ import annotations

import json
import uuid

import streamlit as st

from emporio_agent.config import get_settings, hoje
from emporio_agent.formatting import quebras_duras

SUGESTOES = [
    "Quais violões disponíveis custando até R$1000?",
    "Quanto custa o Takamine GD20?",
    "Qual o endereço da loja? Vocês abrem sábado?",
    "Me arrependi da minha compra, posso devolver meu pedido?",
]

st.set_page_config(page_title="Empório da Música · Tom", page_icon="🎸", layout="centered")


@st.cache_resource(show_spinner="Carregando o agente (a primeira vez demora alguns segundos)...")
def _atendente():
    # Import tardio: o LiteLLM é pesado, então a página aparece antes de ele carregar.
    from emporio_agent.service import Atendente

    return Atendente()


@st.cache_data(show_spinner=False)
def _chaves_faltando(modelo: str) -> list[str]:
    from emporio_agent.service import chaves_faltando

    return chaves_faltando()


def _md(texto: str) -> str:
    # No markdown do Streamlit "$...$" vira fórmula; "R$ 1.000 ... R$ 2.000" quebraria o texto.
    return quebras_duras(texto.replace("$", r"\$"))


def _ferramentas(resp) -> None:
    if not resp.ferramentas:
        return
    with st.expander(f"🔧 {len(resp.ferramentas)} consulta(s) ao sistema", expanded=False):
        for c in resp.ferramentas:
            st.markdown(f"**{c.nome}** `{json.dumps(c.argumentos, ensure_ascii=False)}`")
            st.code(c.resultado[:1500], language="json")


def _nova_sessao() -> str:
    return uuid.uuid4().hex[:12]


settings = get_settings()
sessao = st.query_params.get("sessao")
if not sessao:
    sessao = _nova_sessao()
    st.query_params["sessao"] = sessao

with st.sidebar:
    st.header("🎸 Empório da Música")
    st.caption("Sua música começa aqui.")
    if st.button("Nova conversa", use_container_width=True):
        st.query_params["sessao"] = _nova_sessao()
        st.rerun()
    mostrar = st.toggle("Mostrar consultas ao sistema", value=True)
    st.divider()
    st.caption(f"Modelo: `{settings.llm_model}`")
    st.caption(f"Sessão: `{sessao}`")
    st.caption(f"Data de referência: {hoje():%d/%m/%Y}")

st.title("Tom · assistente virtual")
st.caption("Atendimento da Empório da Música — instrumentos musicais em Campo Grande/MS")

faltando = _chaves_faltando(settings.llm_model)
if faltando:
    st.error(
        f"Defina a chave do modelo `{settings.llm_model}` ({' ou '.join(faltando)}) no arquivo "
        "`.env` (veja `.env.example`) e reinicie o app."
    )
    st.stop()

atendente = _atendente()
turnos = atendente.turnos(sessao)
for pergunta, resp in turnos:
    with st.chat_message("user"):
        st.markdown(_md(pergunta))
    with st.chat_message("assistant", avatar="🎸"):
        if mostrar:
            _ferramentas(resp)
        st.markdown(_md(resp.texto))

pendente = None
if not turnos:
    with st.chat_message("assistant", avatar="🎸"):
        st.markdown(
            "Oi! Eu sou o Tom, da Empório da Música. Posso ajudar com instrumentos, preços, "
            "pedidos e dúvidas sobre a loja. 🎶"
        )
    cols = st.columns(2)
    for i, s in enumerate(SUGESTOES):
        if cols[i % 2].button(s, key=f"sug{i}", use_container_width=True):
            pendente = s

texto = st.chat_input("Escreva sua mensagem...") or pendente
if texto:
    with st.chat_message("user"):
        st.markdown(_md(texto))
    with st.chat_message("assistant", avatar="🎸"):
        with st.spinner("Tom está digitando..."):
            resp = atendente.responder(sessao, texto)
        if mostrar:
            _ferramentas(resp)
        st.markdown(_md(resp.texto))
        if resp.erro:
            st.caption(f":red[erro: {resp.erro}]")
    if pendente:
        st.rerun()
