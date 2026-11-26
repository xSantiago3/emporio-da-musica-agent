from emporio_agent.formatting import brl


def test_quebras_duras():
    from emporio_agent.formatting import quebras_duras

    assert quebras_duras("Opções:\n• A\n\n• B") == "Opções:  \n• A  \n\n• B  "


def test_brl():
    assert brl(2199) == "R$ 2.199,00"
    assert brl(1967.18) == "R$ 1.967,18"
    assert brl(159.9) == "R$ 159,90"


def test_regra_de_venda_status_manda_sobre_estoque(catalogo):
    assert not catalogo.por_id[136].vendavel  # descontinuado com 13 em estoque
    assert not catalogo.por_id[130].vendavel  # coming_soon com 2 em estoque
    assert not catalogo.por_id[96].vendavel  # ativo sem estoque
    assert catalogo.por_id[95].vendavel


def test_descricoes_inconsistentes_sao_detectadas(catalogo):
    suspeitos = {p.id for p in catalogo.produtos if not p.descricao_confiavel}
    assert suspeitos == {135, 136, 137, 139, 140, 142, 144}
    assert "descricao" not in catalogo.obter(135)
    assert "aviso_descricao" in catalogo.obter(135)


def test_promocao_so_vale_ativa(catalogo):
    assert {p.id for p in catalogo.produtos if p.promocao_ativa} == {127, 121, 90, 94}
    crafter = catalogo.por_id[90]
    assert crafter.preco_final == 1967.18  # 2399 - 18%
    gd20 = catalogo.por_id[95]
    assert gd20.promocao_ativa is None  # a "Oferta Especial" de 12% está inativa
    assert "promocoes_encerradas" in catalogo.obter(95)


def test_busca_por_nome_tolera_formato(catalogo):
    for consulta in [
        "Takamine GD20",
        "takamine gd-20",
        "takamine gd 20 dreadnought",
        "takamini gd20",
    ]:
        r = catalogo.buscar(consulta=consulta)
        assert r["produtos"][0]["id"] == 95, consulta


def test_violoes_ate_mil(catalogo):
    r = catalogo.buscar(categoria="violões", preco_max=1000, limite=20)
    ids = {p["id"] for p in r["produtos"]}
    assert ids == {81, 82, 83, 84, 85, 86, 87, 88, 89, 91, 107, 112}
    assert 96 not in ids and 113 not in ids  # sem estoque / descontinuado
    precos = [p["preco"] for p in r["produtos"]]
    assert precos[0] == "R$ 429,90"  # ordenado por preço


def test_filtros_cordas_e_eletronica(catalogo):
    r = catalogo.buscar(categoria="Violões", cordas="nylon", eletroacustico=True, limite=20)
    assert r["total_encontrado"] > 0
    assert all(
        p["specs"]["cordas"] == "nylon" and p["specs"]["eletronica"] == "sim" for p in r["produtos"]
    )


def test_categoria_vazia_avisa(catalogo):
    r = catalogo.buscar(categoria="Cordas Orquestrais")
    assert r["total_encontrado"] == 0
    assert "aviso" in r


def test_indisponivel_sugere_alternativas(catalogo):
    d = catalogo.obter(96)  # Giannini GF-3D, sem estoque
    alts = d["alternativas_disponiveis"]
    assert alts and all(a["categoria"] == "Violões" for a in alts)
    assert all("disponível" in a["disponibilidade"] for a in alts)
