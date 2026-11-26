import json

import pytest

from emporio_agent.pagamento import condicoes_compra, max_parcelas
from emporio_agent.tools import TOOLS, buscar_politicas, buscar_produtos, consultar_pedido


def _call(t, **kwargs) -> dict:
    return json.loads(t.invoke(kwargs))


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (159.9, 3),
        (240, 3),
        (250, 3),
        (400, 5),
        (480, 6),
        (699, 6),
        (700, 7),
        (1200, 12),
        (2199, 12),
    ],
)
def test_max_parcelas_respeita_faixas(valor, esperado):
    assert max_parcelas(valor) == esperado


def test_takamine_gd20_sem_promocao(catalogo):
    r = condicoes_compra(catalogo.por_id[95])
    assert r["preco"] == {"preco_tabela": "R$ 2.199,00"}
    assert r["pix"]["valor"] == "R$ 2.089,05"
    assert r["cartao_credito"]["maximo"] == "12x de R$ 183,25 sem juros"
    assert "combinar_formas" in r


def test_promocao_nao_acumula_com_pix(catalogo):
    r = condicoes_compra(catalogo.por_id[90])  # Crafter HT-100, 18% ativo
    assert r["preco"]["preco_original"] == "R$ 2.399,00"
    assert r["preco"]["preco_promocional"] == "R$ 1.967,18"
    assert r["pix"]["valor"] == "R$ 1.967,18"
    assert "não são cumulativas" in r["pix"]["observacao"]


def test_frete_campo_grande_e_outras(catalogo):
    barato = catalogo.por_id[119]  # ukulele R$ 159,90
    assert condicoes_compra(barato, cidade="Campo Grande")["frete"]["valor"] == "R$ 35,00"
    assert (
        condicoes_compra(catalogo.por_id[95], cidade="campo grande")["frete"]["valor"] == "grátis"
    )
    outras = condicoes_compra(catalogo.por_id[95], cidade="Dourados")["frete"]
    assert "CEP" in outras["valor"] and len(outras["modalidades"]) == 3
    bateria = condicoes_compra(catalogo.por_id[139], cidade="Corumbá")["frete"]
    assert "frete_especial" in bateria


def test_tools_tem_schema_e_descricao():
    nomes = {t.name for t in TOOLS}
    assert nomes == {
        "buscar_produtos",
        "obter_produto",
        "listar_promocoes",
        "calcular_condicoes_compra",
        "consultar_pedido",
        "buscar_politicas",
        "registrar_atendimento_humano",
    }
    for t in TOOLS:
        assert t.description and t.args, t.name
    assert "4.1 Direito de Arrependimento" in buscar_politicas.description


def test_tool_busca_modelo_especifico_indisponivel():
    r = _call(buscar_produtos, consulta="Shelby SN-7C")  # descontinuado
    assert [p["id"] for p in r["correspondencias_indisponiveis"]] == [113]
    assert r["total_encontrado"] == 0  # não devolve "parecidos" no lugar do modelo pedido
    r = _call(buscar_produtos, consulta="Giannini GF-3D")  # ativo, sem estoque
    assert r["correspondencias_indisponiveis"][0]["disponibilidade"] == "sem estoque no momento"
    # As alternativas já vêm na mesma resposta (§7.3), à venda e do mesmo tipo (violão de aço).
    alts = r["alternativas_disponiveis"]
    assert len(alts) == 3
    assert all(a["categoria"] == "Violões" and a["specs"]["cordas"] == "aço" for a in alts)
    # Mesmo pedindo também os indisponíveis, as alternativas vêm junto.
    r = _call(buscar_produtos, consulta="Giannini GF-3D", apenas_disponiveis=False)
    assert r["produtos"][0]["id"] == 96 and len(r["alternativas_disponiveis"]) == 3


def test_tool_busca_por_marca_continua_ampla():
    r = _call(buscar_produtos, consulta="Shelby")
    assert r["total_encontrado"] == 3 and "correspondencias_indisponiveis" not in r


def test_tool_consultar_pedido_json():
    r = _call(consultar_pedido, telefone_ou_email="(67) 99654-7821", numero_pedido=8)
    assert r["verificado"] and r["pedido"]["numero_pedido"] == 8
