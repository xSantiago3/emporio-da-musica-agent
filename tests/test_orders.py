from conftest import HOJE


def test_identifica_por_telefone_em_varios_formatos(pedidos):
    for contato in ["(67) 99654-7821", "67996547821", "+55 67 99654 7821", "99654-7821"]:
        achados = pedidos.identificar(contato)
        assert [c.id for c in achados] == [2], contato


def test_identifica_por_email_case_insensitive(pedidos):
    assert [c.id for c in pedidos.identificar("AnaCarol.Ferreira@coldmail.com")] == [2]


def test_contato_errado_nao_vaza_dados(pedidos):
    r = pedidos.consultar("(67) 90000-0000", 8, HOJE)
    assert r["verificado"] is False
    assert "pedido" not in r


def test_pedido_de_outro_cliente_nao_e_revelado(pedidos):
    # Pedido 1 é do cliente 3; quem pergunta é a cliente 2.
    r = pedidos.consultar("(67) 99654-7821", 1, HOJE)
    assert "pedido" not in r
    assert "Não encontrei o pedido 1" in r["mensagem"]


def test_email_duplicado_pede_telefone(pedidos):
    r = pedidos.consultar("bruno.martins@jmail.com", None, HOJE)
    assert r["verificado"] is False
    assert "mais de um cadastro" in r["mensagem"]


def test_pedido_enviado_atrasado(pedidos):
    r = pedidos.consultar("(67) 99654-7821", 8, HOJE)
    p = r["pedido"]
    assert p["status"] == "enviado"
    assert p["codigo_rastreio"] == "BRJL5544332BR"
    assert "alerta" in p["prazos"]
    assert "não começou" in p["prazos"]["arrependimento (7 dias do recebimento)"]


def test_prazos_pedido_entregue(pedidos):
    # Pedido 7: compra 03/02, entrega prevista 17/02 -> em 25/03: 50 dias da compra, 36 do recebimento.
    p = pedidos.consultar("(67) 99789-0123", 7, HOJE)["pedido"]
    prazos = p["prazos"]
    assert prazos["dias_desde_compra"] == 50
    assert prazos["dias_desde_recebimento_estimado"] == 36
    assert prazos["arrependimento (7 dias do recebimento)"] == "prazo encerrado"
    assert prazos["troca_por_defeito_na_loja (30 dias da compra)"].startswith("prazo encerrado")
    assert prazos["garantia_legal (90 dias do recebimento)"] == "vigente"


def test_lista_pedidos_sem_numero(pedidos):
    r = pedidos.consultar("pedro.oliveira@jmail.com", None, HOJE)  # cliente 3 tem pedidos 1 e 19
    assert {p["numero_pedido"] for p in r["pedidos"]} == {1, 19}
    assert r["cliente_primeiro_nome"] == "Pedro"
