"""Ferramentas expostas ao LLM.

Todas são funções Python determinísticas: o LLM decide QUAL chamar e com quais
argumentos; preços, prazos e regras são calculados aqui e voltam já formatados.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Literal

from langchain_core.tools import tool

from emporio_agent import regras
from emporio_agent.config import agora, get_settings, hoje
from emporio_agent.data.catalog import get_catalogo
from emporio_agent.data.orders import get_pedidos
from emporio_agent.data.policies import get_politicas
from emporio_agent.pagamento import condicoes_compra
from emporio_agent.store_hours import status_loja

Categoria = Literal[
    "Guitarras",
    "Baixos",
    "Baterias e Percussão",
    "Teclados e Pianos",
    "Violões",
    "Instrumentos de Sopro (Madeiras)",
    "Instrumentos de Sopro (Metais)",
    "Cordas Orquestrais",
    "Ukuleles",
]


def _json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False)


@tool(parse_docstring=True)
def buscar_produtos(
    consulta: str | None = None,
    categoria: Categoria | None = None,
    preco_min: float | None = None,
    preco_max: float | None = None,
    cordas: Literal["nylon", "aço"] | None = None,
    eletroacustico: bool | None = None,
    apenas_disponiveis: bool = True,
    limite: int = 10,
) -> str:
    """Busca instrumentos no catálogo (preço, promoção, disponibilidade e especificações).

    Use SEMPRE que o cliente perguntar sobre produtos, preços, estoque ou opções; nunca
    responda isso de memória. Exemplos: "violões até R$1000" -> categoria="Violões",
    preco_max=1000; "quanto custa o Takamine GD20?" -> consulta="Takamine GD20".
    Os filtros de preço consideram o preço final (já com promoção ativa).

    Args:
        consulta: Nome, marca ou modelo procurado (ex.: "Yamaha F310"). Vazio para listar só por filtros.
        categoria: Categoria do catálogo.
        preco_min: Preço mínimo em reais.
        preco_max: Preço máximo em reais.
        cordas: Tipo de corda (violões/ukuleles).
        eletroacustico: True para só eletroacústicos (com captação), False para só acústicos.
        apenas_disponiveis: Se False, inclui itens sem estoque, descontinuados e "em breve".
        limite: Máximo de itens retornados (1 a 15).
    """
    r = get_catalogo().buscar(
        consulta=consulta,
        categoria=categoria,
        preco_min=preco_min,
        preco_max=preco_max,
        cordas=cordas,
        eletroacustico=eletroacustico,
        apenas_disponiveis=apenas_disponiveis,
        limite=max(1, min(int(limite), 15)),
    )
    return _json(r)


@tool(parse_docstring=True)
def obter_produto(produto_id: int) -> str:
    """Detalhes completos de um produto: descrição, specs, promoção ativa, promoções encerradas e, se estiver indisponível ou descontinuado, alternativas à venda.

    Args:
        produto_id: Id do produto (obtido em buscar_produtos).
    """
    return _json(get_catalogo().obter(int(produto_id)))


@tool(parse_docstring=True)
def listar_promocoes(categoria: Categoria | None = None) -> str:
    """Lista as promoções VIGENTES no sistema, com preço original, % de desconto e preço final.

    Só o que esta ferramenta retorna está valendo; campanhas citadas no manual (Black
    Friday etc.) não valem se não aparecerem aqui.

    Args:
        categoria: Filtra por categoria (opcional).
    """
    return _json(get_catalogo().promocoes_ativas(categoria))


@tool(parse_docstring=True)
def calcular_condicoes_compra(
    produto_id: int, quantidade: int = 1, cidade: str | None = None
) -> str:
    """Calcula preço no PIX, parcelamento no cartão, combinação de formas e frete para um produto.

    Use quando o cliente perguntar "quanto fica no PIX", "parcela em quantas vezes",
    "qual o frete", etc. Não faça contas por conta própria: use os valores retornados.

    Args:
        produto_id: Id do produto (obtido em buscar_produtos).
        quantidade: Quantidade de unidades.
        cidade: Cidade de entrega, se o cliente informou (define a regra de frete).
    """
    produto = get_catalogo().por_id.get(int(produto_id))
    if not produto:
        return _json({"erro": f"Produto {produto_id} não encontrado."})
    return _json(condicoes_compra(produto, quantidade, cidade))


@tool(parse_docstring=True)
def consultar_pedido(telefone_ou_email: str, numero_pedido: int | None = None) -> str:
    """Consulta status, rastreio, itens e prazos (arrependimento/troca/garantia) de pedidos do cliente.

    Exige o telefone ou e-mail usado na compra para confirmar a identidade (LGPD). Se o
    cliente não souber o número do pedido, chame só com o contato para listar os pedidos
    dele. Nunca invente nem "chute" um contato.

    Args:
        telefone_ou_email: Telefone (com DDD) ou e-mail informado pelo cliente nesta conversa.
        numero_pedido: Número do pedido, se o cliente informou.
    """
    n = int(numero_pedido) if numero_pedido is not None else None
    return _json(get_pedidos().consultar(telefone_ou_email, n, hoje()))


@tool(parse_docstring=True)
def buscar_politicas(pergunta: str, secoes: list[str] | None = None) -> str:
    """Busca trechos do manual de políticas da loja: horários, endereço/contato, pagamento e parcelamento, trocas e devoluções, frete e entregas, rastreio, promoções, garantia, privacidade (LGPD) e diretrizes de atendimento.

    Use para qualquer pergunta sobre regras e informações gerais da loja. Baseie a
    resposta só no texto retornado.

    Args:
        pergunta: A dúvida do cliente em palavras-chave (ex.: "devolução arrependimento prazo").
        secoes: Números de seção para buscar direto (ex.: ["4.1", "8.1"]), se já souber.
    """
    resultados = get_politicas().buscar(pergunta, k=3, secoes=secoes)
    if not resultados:
        return _json(
            {"resultado": "Nada encontrado no manual. Não invente: registre para a gerência."}
        )
    return _json({"trechos": resultados})


@tool(parse_docstring=True)
def registrar_atendimento_humano(
    motivo: Literal["reclamacao", "duvida_politica", "pedido_atrasado", "devolucao_troca", "outro"],
    resumo: str,
    contato: str | None = None,
    numero_pedido: int | None = None,
    protocolo_existente: str | None = None,
) -> str:
    """Registra o caso para a equipe humana (reclamações, pedidos atrasados, solicitações de troca/devolução, dúvidas que o manual não cobre).

    Um protocolo por assunto: se já abriu um nesta conversa para o mesmo pedido/caso, passe
    o número em protocolo_existente para complementar em vez de abrir outro.

    Args:
        motivo: Tipo do caso.
        resumo: Resumo objetivo do que o cliente precisa, em uma ou duas frases.
        contato: Telefone ou e-mail para retorno, se o cliente informou.
        numero_pedido: Número do pedido relacionado, se houver.
        protocolo_existente: Protocolo já aberto nesta conversa para o mesmo caso (complemento).
    """
    agora_ = agora()
    protocolo = protocolo_existente or f"EM-{agora_:%Y%m%d}-{uuid.uuid4().hex[:4].upper()}"
    registro = {
        "protocolo": protocolo,
        "tipo": "complemento" if protocolo_existente else "abertura",
        "registrado_em": datetime.now().isoformat(timespec="seconds"),
        "motivo": motivo,
        "resumo": resumo,
        "contato": contato,
        "numero_pedido": numero_pedido,
    }
    destino = get_settings().processed_dir
    destino.mkdir(parents=True, exist_ok=True)
    with open(destino / "atendimentos_humanos.jsonl", "a", encoding="utf-8") as f:
        f.write(_json(registro) + "\n")
    loja = status_loja(agora_)
    r = {
        "protocolo": protocolo,
        "situacao": "caso complementado" if protocolo_existente else "caso aberto",
        "prazo_retorno": regras.PRAZO_RETORNO_HUMANO,
        "loja_aberta_agora": loja["loja_aberta"],
    }
    if not loja["loja_aberta"]:
        r["equipe_retorna"] = loja.get("proxima_abertura")
    return _json(r)


def _descricao_politicas() -> str:
    secoes = "; ".join(get_politicas().indice())
    return f"{buscar_politicas.description}\n\nSeções disponíveis: {secoes}."


buscar_politicas.description = _descricao_politicas()

TOOLS = [
    buscar_produtos,
    obter_produto,
    listar_promocoes,
    calcular_condicoes_compra,
    consultar_pedido,
    buscar_politicas,
    registrar_atendimento_humano,
]
