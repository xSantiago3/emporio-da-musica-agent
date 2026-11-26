"""Interface web simples do agente. Rode com: uv run emporio ui"""

from __future__ import annotations

import streamlit as st

from emporio_agent.config import get_settings, hoje
from emporio_agent.service import Atendente, Resposta, chaves_faltando, resumo_args

SUGESTOES = [
    "Quais violões disponíveis custando até R$1000?",
    "Quanto custa o Takamine GD20?",
    "Qual o endereço da loja? Vocês abrem sábado?",
    "Me arrependi da minha compra, posso devolver meu pedido?",
]

st.set_page_config(page_title="Empório da Música · Tom", page_icon="🎸", layout="centered")


@st.cache_resource(show_spinner="Carregando o agente...")
def _atendente() -> Atendente:
    return Atendente()


def _md(texto: str) -> str:
    # No markdown do Streamlit "$...$" vira fórmula; "R$ 1.000 ... R$ 2.000" quebraria o texto.
    return texto.replace("$", r"\$")


def _ferramentas(resp: Resposta) -> None:
    if not resp.ferramentas:
        return
    with st.expander(f"🔧 {len(resp.ferramentas)} consulta(s) ao sistema", expanded=False):
        for c in resp.ferramentas:
            st.markdown(f"**{c.nome}** `{resumo_args(c.argumentos)}`")
            st.code(c.resultado[:1500], language="json")


settings = get_settings()
sessao = st.query_params.get("sessao")
if not sessao:
    sessao = Atendente.nova_sessao()
    st.query_params["sessao"] = sessao

with st.sidebar:
    st.header("🎸 Empório da Música")
    st.caption("Sua música começa aqui.")
    if st.button("Nova conversa", use_container_width=True):
        st.query_params["sessao"] = Atendente.nova_sessao()
        st.rerun()
    mostrar = st.toggle("Mostrar consultas ao sistema", value=True)
    st.divider()
    st.caption(f"Modelo: `{settings.llm_model}`")
    st.caption(f"Sessão: `{sessao}`")
    st.caption(f"Data de referência: {hoje():%d/%m/%Y}")

st.title("Tom · assistente virtual")
st.caption("Atendimento da Empório da Música — instrumentos musicais em Campo Grande/MS")

faltando = chaves_faltando()
if faltando:
    st.error(
        f"Faltam variáveis para o modelo `{settings.llm_model}`: {', '.join(faltando)}. "
        "Configure o arquivo `.env` (veja `.env.example`) e recarregue a página."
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
            "Oi! Eu sou o Tom, da Empório da Música. Posso ajudar com instrumentos, preços, pedidos e dúvidas sobre a loja. 🎶"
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
