"""Cálculo determinístico de condições de compra: PIX, parcelamento e frete (§3, §5, §6.2)."""

from __future__ import annotations

from emporio_agent import regras
from emporio_agent.data.catalog import Produto
from emporio_agent.formatting import brl, normalizar


def max_parcelas(valor: float) -> int:
    """Maior número de parcelas sem juros que respeita a parcela mínima da faixa (§3.1)."""
    melhor = 1
    for n in range(1, regras.PARCELAS_MAX + 1):
        minimo = next(m for limite, m in regras.FAIXAS_PARCELAMENTO if n <= limite)
        if valor / n >= minimo:
            melhor = n
    return melhor


def parcelamento(valor: float) -> dict:
    n_max = max_parcelas(valor)
    vitrine = sorted({n for n in (1, 3, 6, 10, 12, n_max) if n <= n_max})
    return {
        "maximo": f"{n_max}x de {brl(valor / n_max)} sem juros",
        "opcoes": [f"{n}x de {brl(valor / n)}" for n in vitrine],
        "regra": "Até 3x: parcela mín. R$ 50,00 · 4x a 6x: mín. R$ 80,00 · 7x a 12x: mín. R$ 100,00",
    }


def frete(valor: float, cidade: str | None, categoria: str) -> dict:
    especial = categoria in regras.CATEGORIAS_FRETE_ESPECIAL
    local = {
        "regiao": "Região metropolitana de Campo Grande",
        "valor": "grátis" if valor > regras.FRETE_GRATIS_ACIMA_DE else brl(regras.FRETE_FIXO_LOCAL),
        "prazo": regras.PRAZO_LOCAL,
        "regra": "Grátis para pedidos acima de R$ 500,00; abaixo disso, taxa fixa de R$ 35,00.",
    }
    outras = {
        "regiao": "Outras cidades",
        "valor": "calculado pelo CEP de destino, peso e dimensões no fechamento do pedido",
        "modalidades": regras.MODALIDADES_ENVIO,
        "observacao": "Todos os envios têm rastreamento e seguro incluído.",
    }
    if especial:
        outras["frete_especial"] = (
            "Instrumento de grande porte: pode exigir frete especial com cotação individual."
        )
    if cidade is None:
        return {"campo_grande": local, "outras_cidades": outras}
    if normalizar(cidade) in regras.CIDADES_LOCAIS:
        return local
    return {"cidade": cidade} | outras


def condicoes_compra(produto: Produto, quantidade: int = 1, cidade: str | None = None) -> dict:
    quantidade = max(1, int(quantidade))
    promo = produto.promocao_ativa
    preco_tabela = produto.preco * quantidade
    subtotal = round(produto.preco_final * quantidade, 2)

    r: dict = {
        "produto": produto.nome,
        "produto_id": produto.id,
        "quantidade": quantidade,
        "disponibilidade": produto.disponibilidade,
    }
    if not produto.vendavel:
        r["aviso"] = "Produto não está disponível para venda no momento; condições só informativas."
    if quantidade > produto.estoque and produto.vendavel:
        r["aviso"] = f"Só há {produto.estoque} unidade(s) em estoque."

    if promo:
        r["preco"] = {
            "preco_original": brl(preco_tabela),
            "promocao": f"{promo.descricao} ({promo.desconto_percent:g}% off)",
            "preco_promocional": brl(subtotal),
        }
        r["pix"] = {
            "valor": brl(subtotal),
            "observacao": "Sem os 5% extras do PIX: promoções não são cumulativas (§6.2).",
        }
    else:
        r["preco"] = {"preco_tabela": brl(subtotal)}
        pix = round(subtotal * (1 - regras.PIX_DESCONTO), 2)
        r["pix"] = {
            "valor": brl(pix),
            "economia": brl(subtotal - pix),
            "observacao": "5% de desconto no PIX à vista.",
        }
    r["debito_ou_boleto"] = {
        "valor": brl(subtotal),
        "observacao": f"À vista; boleto compensa em até {regras.BOLETO_COMPENSACAO_DIAS_UTEIS} dias úteis.",
    }
    r["cartao_credito"] = parcelamento(subtotal)
    if subtotal > regras.COMBINAR_FORMAS_ACIMA_DE:
        r["combinar_formas"] = "Permitido combinar formas de pagamento (ex.: PIX + cartão)."
    r["frete"] = frete(subtotal, cidade, produto.categoria)
    return r
