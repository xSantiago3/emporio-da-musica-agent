"""Manual de políticas: extração do PDF, divisão por seção e busca BM25.

Por que BM25 e não embeddings: o manual é pequeno (8 páginas, ~25 seções) e bem
estruturado por títulos; a busca lexical é determinística, não custa nada e não depende
de o provedor de LLM escolhido oferecer modelo de embedding. A ferramenta também aceita
o número da seção diretamente, então o LLM pode pedir "4.1" quando já sabe o que quer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader
from rank_bm25 import BM25Okapi

from emporio_agent.config import get_settings
from emporio_agent.formatting import normalizar, tokens

_CABECALHO = "empório da música manual de políticas e procedimentos"
_RE_TOPO = re.compile(r"^(\d{1,2})\.\s+(\S.*)$")
_RE_SUB = re.compile(r"^(\d{1,2})\.(\d{1,2})\s+(\S.*)$")

# Vocabulário de cliente -> termos usados no manual (expansão de consulta para o BM25).
_SINONIMOS: list[set[str]] = [
    {"devolver", "devolucao", "arrependi", "arrependimento", "desistir", "reembolso", "estorno"},
    {
        "horario",
        "abre",
        "fecha",
        "funcionamento",
        "aberto",
        "aberta",
        "expediente",
        "sabado",
        "domingo",
        "feriado",
    },
    {
        "endereco",
        "fica",
        "localizacao",
        "rua",
        "onde",
        "cnpj",
        "telefone",
        "email",
        "contato",
        "empresa",
    },
    {"parcelar", "parcela", "parcelamento", "vezes", "cartao", "credito", "juro"},
    {"pagamento", "pagar", "pix", "boleto", "debito", "forma"},
    {
        "frete",
        "entrega",
        "entregar",
        "envio",
        "enviar",
        "correio",
        "sedex",
        "pac",
        "jadlog",
        "prazo",
    },
    {"garantia", "defeito", "quebrou", "estragou", "problema", "conserto", "fabricante"},
    {"troca", "trocar", "preferencia", "cor", "tamanho"},
    {"rastreio", "rastrear", "rastreamento", "codigo", "encomenda"},
    {"promocao", "desconto", "black", "friday", "liquidacao", "cupom", "oferta", "cumulativa"},
    {"dado", "lgpd", "privacidade", "excluir", "pessoal"},
    {"acessorio", "corda", "palheta", "cabo", "case", "pedal", "amplificador", "capa"},
    {"reclamacao", "reclamar", "insatisfeito", "atendimento", "gerente", "gerencia"},
]
_SINONIMOS = [{t for w in g for t in tokens(w)} for g in _SINONIMOS]


@dataclass
class Secao:
    id: str  # "4.1" ou "2"
    titulo: str  # "4. Política de Trocas e Devoluções > 4.1 Direito de Arrependimento"
    texto: str

    def as_dict(self) -> dict:
        return {"secao": self.id, "titulo": self.titulo, "texto": self.texto}


def _linhas_do_pdf(pdf: Path) -> list[str]:
    reader = PdfReader(pdf)
    linhas: list[str] = []
    for page in reader.pages[1:]:  # a página 1 é a capa (dados repetidos na seção 1.2)
        for bruta in page.extract_text(extraction_mode="layout").splitlines():
            linha = bruta.strip()
            if not linha or linha.lower() == _CABECALHO or re.fullmatch(r"Página \d+", linha):
                continue
            # Tabelas vêm alinhadas por espaços: colunas viram " | ".
            linha = re.sub(r"\s{3,}", " | ", linha)
            linhas.append(linha)
    return linhas


def extrair_secoes(pdf: Path) -> list[Secao]:
    secoes: list[Secao] = []
    topo_num, topo_titulo = 0, ""
    atual: Secao | None = None

    def fechar() -> None:
        if atual and atual.texto.strip():
            atual.texto = atual.texto.strip()
            secoes.append(atual)

    for linha in _linhas_do_pdf(pdf):
        m_sub = _RE_SUB.match(linha)
        m_topo = _RE_TOPO.match(linha)
        # Só é título de seção se seguir a numeração (evita confundir com listas "1. Saudação").
        if m_sub and int(m_sub.group(1)) == topo_num:
            fechar()
            sid = f"{m_sub.group(1)}.{m_sub.group(2)}"
            atual = Secao(sid, f"{topo_titulo} > {sid} {m_sub.group(3)}", "")
        elif m_topo and int(m_topo.group(1)) == topo_num + 1:
            fechar()
            topo_num = int(m_topo.group(1))
            topo_titulo = f"{topo_num}. {m_topo.group(2)}"
            atual = Secao(str(topo_num), topo_titulo, "")
        elif atual is not None:
            atual.texto += linha + "\n"
    fechar()
    return secoes


class Politicas:
    def __init__(self, secoes: list[Secao]):
        self.secoes = secoes
        self.por_id = {s.id: s for s in secoes}
        # Título entra duas vezes: pesa mais que o corpo.
        corpus = [
            tokens(f"{s.titulo} {s.titulo} {s.texto}", remover_stopwords=True) for s in secoes
        ]
        self._bm25 = BM25Okapi(corpus)

    @classmethod
    def carregar(cls, pdf: Path | None = None) -> Politicas:
        pdf = pdf or get_settings().raw_dir / "politicas_da_loja.pdf"
        return cls(extrair_secoes(pdf))

    def indice(self) -> list[str]:
        return [s.titulo.split(" > ")[-1] for s in self.secoes]

    @staticmethod
    def _expandir(q: list[str]) -> list[str]:
        extra = [t for g in _SINONIMOS if g & set(q) for t in g]
        return q + extra

    def buscar(self, pergunta: str, k: int = 3, secoes: list[str] | None = None) -> list[dict]:
        escolhidas: list[Secao] = []
        for sid in secoes or []:
            sid = normalizar(sid).replace(" ", ".")
            # "4" traz a seção 4 inteira (introdução + subseções).
            alvo = [s for s in self.secoes if s.id == sid or s.id.startswith(f"{sid}.")]
            escolhidas += [s for s in alvo if s not in escolhidas]
        if pergunta and pergunta.strip():
            q = self._expandir(tokens(pergunta, remover_stopwords=True))
            scores = self._bm25.get_scores(q)
            ranking = sorted(range(len(self.secoes)), key=lambda i: -scores[i])
            for i in ranking[:k]:
                if scores[i] > 0 and self.secoes[i] not in escolhidas:
                    escolhidas.append(self.secoes[i])
        return [s.as_dict() for s in escolhidas]


@lru_cache
def get_politicas() -> Politicas:
    return Politicas.carregar()
