"""Catálogo de produtos: carga, tratamento dos CSVs e consultas usadas pelas ferramentas."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

from emporio_agent.config import get_settings
from emporio_agent.formatting import brl, normalizar, tokens

# Marcas e famílias de modelo usadas para detectar descrições que falam de outro produto
# (ex.: "Music Man Bass 1X" com descrição de um "Fender Jazz Bass").
MARCAS = [
    "yamaha",
    "tagima",
    "giannini",
    "rozini",
    "shelby",
    "crafter",
    "martin",
    "taylor",
    "takamine",
    "kala",
    "ohana",
    "kalani",
    "fender",
    "gibson",
    "ibanez",
    "prs",
    "music man",
    "pearl",
    "tama",
    "korg",
    "nord",
    "roland",
]
FAMILIAS = {
    "jazz bass": "fender",
    "precision": "fender",
    "stratocaster": "fender",
    "telecaster": "fender",
    "stingray": "music man",
    "les paul": "gibson",
    "export": "pearl",
    "stage custom": "yamaha",
    "nord stage": "nord",
}

STATUS_LABEL = {
    "active": "disponível",
    "discontinued": "descontinuado (não faz mais parte do catálogo)",
    "coming_soon": "em breve (ainda não está à venda)",
}

SPEC_CHAVES = {
    "top": "tampo",
    "back_sides": "fundo_e_laterais",
    "neck": "braco",
    "strings": "cordas",
    "scale": "escala",
    "electronics": "eletronica",
    "color": "cor",
    "body": "corpo",
    "shells": "cascos",
    "pieces": "pecas",
    "hardware": "ferragens",
    "keys": "teclas",
    "type": "tipo",
    "polyphony": "polifonia",
}
SPEC_VALORES = {"steel": "aço", "yes": "sim", "no": "não", "included": "inclusas"}


def _marcas_em(texto: str) -> set[str]:
    t = f" {normalizar(texto)} "
    achadas = {m for m in MARCAS if f" {m} " in t}
    achadas |= {marca for fam, marca in FAMILIAS.items() if f" {fam} " in t}
    return achadas


@dataclass
class Promocao:
    id: int
    descricao: str
    desconto_percent: float
    ativa: bool


@dataclass
class Produto:
    id: int
    nome: str
    categoria: str
    categoria_id: int
    preco: float
    descricao: str
    estoque: int
    status: str
    specs: dict[str, str]
    criado_em: str
    descricao_confiavel: bool = True
    promocoes: list[Promocao] = field(default_factory=list)
    _texto_busca: list[str] = field(default_factory=list, repr=False)

    @property
    def promocao_ativa(self) -> Promocao | None:
        ativas = [p for p in self.promocoes if p.ativa]
        return max(ativas, key=lambda p: p.desconto_percent) if ativas else None

    @property
    def preco_final(self) -> float:
        promo = self.promocao_ativa
        return round(self.preco * (1 - promo.desconto_percent / 100), 2) if promo else self.preco

    @property
    def vendavel(self) -> bool:
        """Só está à venda o que está ativo E tem estoque (status manda sobre estoque)."""
        return self.status == "active" and self.estoque > 0

    @property
    def disponibilidade(self) -> str:
        if self.status != "active":
            return STATUS_LABEL.get(self.status, self.status)
        if self.estoque <= 0:
            return "sem estoque no momento"
        if self.estoque <= 2:
            return f"disponível (últimas {self.estoque} unidades)"
        return "disponível"

    def resumo(self) -> dict:
        """Representação enxuta, já formatada, para devolver ao LLM."""
        promo = self.promocao_ativa
        d: dict = {
            "id": self.id,
            "nome": self.nome,
            "categoria": self.categoria,
            "preco": brl(self.preco),
            "disponibilidade": self.disponibilidade,
        }
        if promo:
            d["promocao"] = {
                "nome": promo.descricao,
                "desconto": f"{promo.desconto_percent:g}%",
                "preco_original": brl(self.preco),
                "preco_promocional": brl(self.preco_final),
            }
        if self.vendavel:
            d["estoque"] = self.estoque
        d["specs"] = self.specs
        return d

    def detalhes(self) -> dict:
        d = self.resumo()
        if self.descricao_confiavel:
            d["descricao"] = self.descricao
        else:
            d["aviso_descricao"] = (
                "A descrição cadastrada deste item não confere com o produto (cita outra "
                "marca/modelo). Use só nome, preço, disponibilidade e specs."
            )
        encerradas = [p for p in self.promocoes if not p.ativa]
        if encerradas:
            d["promocoes_encerradas"] = [
                f"{p.descricao} ({p.desconto_percent:g}%)" for p in encerradas
            ]
        return d


class Catalogo:
    def __init__(self, produtos: list[Produto], categorias: dict[int, str]):
        self.produtos = produtos
        self.por_id = {p.id: p for p in produtos}
        self.categorias = categorias

    # ------------------------------------------------------------------ carga
    @classmethod
    def carregar(cls, raw_dir: Path | None = None) -> Catalogo:
        raw_dir = raw_dir or get_settings().raw_dir
        cats = pd.read_csv(raw_dir / "categories.csv")
        prods = pd.read_csv(raw_dir / "products.csv")
        promos = pd.read_csv(raw_dir / "promotions.csv")

        categorias = dict(
            zip(cats["category_id"].astype(int), cats["name"].str.strip(), strict=True)
        )

        promos_por_produto: dict[int, list[Promocao]] = {}
        for r in promos.itertuples(index=False):
            promos_por_produto.setdefault(int(r.product_id), []).append(
                Promocao(
                    id=int(r.promotion_id),
                    descricao=str(r.description).strip(),
                    desconto_percent=float(r.discount_percent),
                    ativa=bool(int(r.is_active)),
                )
            )

        produtos: list[Produto] = []
        for r in prods.itertuples(index=False):
            specs_raw = json.loads(r.specs) if isinstance(r.specs, str) and r.specs else {}
            specs = {
                SPEC_CHAVES.get(k, k): SPEC_VALORES.get(str(v).strip(), str(v).strip())
                for k, v in specs_raw.items()
            }
            nome = str(r.name).strip()
            descricao = str(r.description).strip()
            marcas_desc = _marcas_em(descricao)
            confiavel = not marcas_desc or bool(marcas_desc & _marcas_em(nome))
            categoria = categorias.get(int(r.category_id), "Outros")
            p = Produto(
                id=int(r.product_id),
                nome=nome,
                categoria=categoria,
                categoria_id=int(r.category_id),
                preco=float(r.price_brl),
                descricao=descricao,
                estoque=int(r.stock_quantity),
                status=str(r.status).strip(),
                specs=specs,
                criado_em=str(r.created_at),
                descricao_confiavel=confiavel,
                promocoes=promos_por_produto.get(int(r.product_id), []),
            )
            texto = " ".join([nome, categoria, " ".join(specs.values())])
            if confiavel:
                texto += " " + descricao
            p._texto_busca = tokens(texto)
            produtos.append(p)
        return cls(produtos, categorias)

    # -------------------------------------------------------------- consultas
    def resolver_categoria(self, nome: str | None) -> str | None:
        if not nome:
            return None
        alvo = set(tokens(nome, remover_stopwords=True))
        for cat in self.categorias.values():
            if alvo and alvo <= set(tokens(cat)) or normalizar(nome) == normalizar(cat):
                return cat
        sinonimos = {
            "contrabaixo": "Baixos",
            "bateria": "Baterias e Percussão",
            "percussao": "Baterias e Percussão",
            "piano": "Teclados e Pianos",
            "sintetizador": "Teclados e Pianos",
            "teclado": "Teclados e Pianos",
            "violino": "Cordas Orquestrais",
            "violoncelo": "Cordas Orquestrais",
            "flauta": "Instrumentos de Sopro (Madeiras)",
            "sax": "Instrumentos de Sopro (Madeiras)",
            "saxofone": "Instrumentos de Sopro (Madeiras)",
            "trompete": "Instrumentos de Sopro (Metais)",
            "trombone": "Instrumentos de Sopro (Metais)",
            "guitarra": "Guitarras",
            "violao": "Violões",
            "ukulele": "Ukuleles",
            "baixo": "Baixos",
        }
        for t in alvo:
            if t in sinonimos:
                return sinonimos[t]
        return None

    @staticmethod
    def _score(consulta_toks: list[str], produto: Produto) -> float:
        """Fração dos termos da consulta encontrados no produto (tolera erros de digitação)."""
        if not consulta_toks:
            return 1.0
        achados = 0
        for q in consulta_toks:
            if any(
                q == t or (len(q) >= 4 and fuzz.ratio(q, t) >= 85) for t in produto._texto_busca
            ):
                achados += 1
        return achados / len(consulta_toks)

    def buscar(
        self,
        consulta: str | None = None,
        categoria: str | None = None,
        preco_min: float | None = None,
        preco_max: float | None = None,
        cordas: str | None = None,
        eletroacustico: bool | None = None,
        apenas_disponiveis: bool = True,
        limite: int = 10,
    ) -> dict:
        cat = self.resolver_categoria(categoria) if categoria else None
        if categoria and not cat:
            return {
                "total_encontrado": 0,
                "produtos": [],
                "aviso": f"Categoria '{categoria}' não existe.",
            }

        candidatos = list(self.produtos)
        if cat:
            candidatos = [p for p in candidatos if p.categoria == cat]
        if preco_min is not None:
            candidatos = [p for p in candidatos if p.preco_final >= preco_min]
        if preco_max is not None:
            candidatos = [p for p in candidatos if p.preco_final <= preco_max]
        if cordas:
            alvo = "nylon" if "nylon" in normalizar(cordas) else "aço"
            candidatos = [p for p in candidatos if p.specs.get("cordas") == alvo]
        if eletroacustico is not None:
            esperado = "sim" if eletroacustico else "não"
            candidatos = [p for p in candidatos if p.specs.get("eletronica") == esperado]

        q_toks = tokens(consulta, remover_stopwords=True) if consulta else []
        indisponiveis_relevantes: list[Produto] = []
        if q_toks:
            pontuados = [(self._score(q_toks, p), p) for p in candidatos]
            # O corte é relativo ao melhor resultado de TODO o catálogo: se o cliente pediu um
            # modelo específico que está indisponível, não queremos devolver só "parecidos".
            melhor = max((s for s, _ in pontuados), default=0)
            corte = max(0.5, melhor - 0.34)
            pontuados = [(s, p) for s, p in pontuados if s >= corte and s > 0]
            pontuados.sort(key=lambda sp: (-sp[0], sp[1].preco_final))
            candidatos = [p for _, p in pontuados]
            if apenas_disponiveis:
                melhor_vendavel = max((s for s, p in pontuados if p.vendavel), default=0)
                indisponiveis_relevantes = [
                    p for s, p in pontuados if not p.vendavel and s > melhor_vendavel
                ][:3]
        else:
            candidatos.sort(key=lambda p: p.preco_final)
        if apenas_disponiveis:
            candidatos = [p for p in candidatos if p.vendavel]

        resultado: dict = {
            "total_encontrado": len(candidatos),
            "produtos": [p.resumo() for p in candidatos[:limite]],
        }
        if indisponiveis_relevantes:
            resultado["correspondencias_indisponiveis"] = [
                p.resumo() for p in indisponiveis_relevantes
            ]
        # Se o item mais relevante para a busca não está à venda (venha ele da lista principal,
        # quando apenas_disponiveis=False, ou das correspondências), as alternativas já vão junto.
        alvo = indisponiveis_relevantes[0] if indisponiveis_relevantes else None
        if alvo is None and q_toks and candidatos and not candidatos[0].vendavel:
            alvo = candidatos[0]
        if alvo is not None:
            resultado["alternativas_disponiveis"] = [p.resumo() for p in self.alternativas(alvo)]
            resultado["observacao_indisponiveis"] = (
                f"'{alvo.nome}' não está à venda agora ({alvo.disponibilidade}). Informe isso e "
                "já sugira as alternativas disponíveis listadas (§7.3)."
            )
        if cat:
            resultado["categoria"] = cat
            if not any(p.categoria == cat for p in self.produtos):
                resultado["aviso"] = f"No momento não temos nenhum modelo de {cat} no catálogo."
        if len(candidatos) > limite:
            resultado["observacao"] = f"Mostrando {limite} de {len(candidatos)}; refine a busca."
        return resultado

    def alternativas(self, produto: Produto, n: int = 3) -> list[Produto]:
        """Itens à venda da mesma categoria com preço mais próximo (§7.3)."""
        pares = [
            p
            for p in self.produtos
            if p.categoria == produto.categoria and p.vendavel and p.id != produto.id
        ]

        # Prioriza o mesmo tipo de corda / eletrônica, quando houver.
        def chave(p: Produto) -> tuple:
            mesmo_tipo = all(
                p.specs.get(k) == produto.specs.get(k) for k in ("cordas", "eletronica")
            )
            return (not mesmo_tipo, abs(p.preco_final - produto.preco))

        return sorted(pares, key=chave)[:n]

    def obter(self, produto_id: int) -> dict:
        p = self.por_id.get(produto_id)
        if not p:
            return {
                "erro": f"Produto {produto_id} não encontrado. Use buscar_produtos para achar o id."
            }
        d = p.detalhes()
        if not p.vendavel:
            d["alternativas_disponiveis"] = [a.resumo() for a in self.alternativas(p)]
        return d

    def promocoes_ativas(self, categoria: str | None = None) -> dict:
        cat = self.resolver_categoria(categoria) if categoria else None
        itens = [p for p in self.produtos if p.promocao_ativa and (not cat or p.categoria == cat)]
        itens.sort(key=lambda p: -p.promocao_ativa.desconto_percent)  # type: ignore[union-attr]
        return {
            "total": len(itens),
            "promocoes": [p.resumo() for p in itens],
            "regras": "Promoções não são cumulativas: o desconto de 5% no PIX não vale sobre preço promocional.",
        }

    # -------------------------------------------------------- qualidade dados
    def relatorio_qualidade(self) -> list[tuple[str, str]]:
        r: list[tuple[str, str]] = []
        ids = sorted(p.id for p in self.produtos if not p.descricao_confiavel)
        if ids:
            r.append(
                (
                    "Descrição cita outra marca/modelo (ignorada pelo agente)",
                    ", ".join(map(str, ids)),
                )
            )
        for status, rotulo in (
            ("discontinued", "Descontinuado com estoque > 0"),
            ("coming_soon", "'Em breve' com estoque > 0"),
        ):
            ids = [p.id for p in self.produtos if p.status == status and p.estoque > 0]
            if ids:
                r.append((rotulo + " (tratado como não vendável)", ", ".join(map(str, ids))))
        ids = [p.id for p in self.produtos if p.status == "active" and p.estoque == 0]
        if ids:
            r.append(("Ativo sem estoque (oferecer alternativas)", ", ".join(map(str, ids))))
        vazias = [
            c
            for cid, c in self.categorias.items()
            if not any(p.categoria_id == cid for p in self.produtos)
        ]
        if vazias:
            r.append(("Categorias sem nenhum produto", "; ".join(vazias)))
        multi = [p.id for p in self.produtos if len(p.promocoes) > 1]
        if multi:
            r.append(("Produtos com mais de uma promoção cadastrada", ", ".join(map(str, multi))))
        ativas = [p.id for p in self.produtos if p.promocao_ativa]
        r.append(("Produtos com promoção ativa (is_active=1)", ", ".join(map(str, ativas))))
        return r


@lru_cache
def get_catalogo() -> Catalogo:
    return Catalogo.carregar()
