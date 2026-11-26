from datetime import datetime

import pytest

from emporio_agent.config import TZ
from emporio_agent.data.policies import Politicas
from emporio_agent.store_hours import status_loja


@pytest.fixture(scope="module")
def politicas() -> Politicas:
    return Politicas.carregar()


def test_secoes_extraidas(politicas):
    ids = [s.id for s in politicas.secoes]
    for esperado in [
        "1",
        "1.2",
        "2",
        "3",
        "3.1",
        "4.1",
        "4.4",
        "5.1",
        "5.2",
        "6.2",
        "7.1",
        "7.3",
        "8.1",
        "9",
        "10",
    ]:
        assert esperado in ids
    # A lista numerada do fluxo de atendimento (7.2) não pode virar seção.
    assert "Saudação" not in " ".join(s.titulo for s in politicas.secoes)
    assert "Saudação" in politicas.por_id["7.2"].texto


def test_tabelas_preservadas(politicas):
    horario = politicas.por_id["2"].texto
    assert "Sábado | 09:00 às 13:00" in horario


@pytest.mark.parametrize(
    ("pergunta", "secao_esperada"),
    [
        ("Me arrependi da compra, posso devolver?", "4.1"),
        ("vocês abrem sábado? qual o horário", "2"),
        ("dá pra parcelar em 12x no cartão?", "3.1"),
        ("qual o endereço da loja", "1.2"),
        ("frete para Dourados, quanto tempo demora a entrega por sedex", "5.2"),
        ("meu violão veio com defeito", "4.2"),
        ("o desconto do pix vale junto com a promoção?", "6.2"),
        ("vocês vendem cordas e amplificador?", "1"),
        ("como rastrear meu pedido", "5.3"),
    ],
)
def test_busca_encontra_secao_certa(politicas, pergunta, secao_esperada):
    achadas = [r["secao"] for r in politicas.buscar(pergunta, k=3)]
    assert secao_esperada in achadas, (pergunta, achadas)


def test_busca_por_numero_de_secao(politicas):
    r = politicas.buscar("", secoes=["4"])
    assert [x["secao"] for x in r] == ["4", "4.1", "4.2", "4.3", "4.4"]


def _dt(*args):
    return datetime(*args, tzinfo=TZ)


def test_loja_aberta_em_dia_util():
    s = status_loja(_dt(2026, 11, 26, 10, 0))  # quinta
    assert s["loja_aberta"] and s["fecha_hoje_as"] == "18:00"


def test_sabado_a_tarde_reabre_segunda():
    s = status_loja(_dt(2026, 11, 28, 14, 0))
    assert not s["loja_aberta"]
    assert s["proxima_abertura"].startswith("segunda-feira (30/11) às 09:00")


def test_feriado_fechado():
    s = status_loja(_dt(2026, 12, 25, 10, 0))  # Natal, sexta
    assert not s["loja_aberta"] and "feriado_hoje" in s
    assert s["proxima_abertura"].startswith("amanhã (26/12)")
