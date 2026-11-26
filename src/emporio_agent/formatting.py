"""Helpers de formatação e normalização de texto."""

from __future__ import annotations

import re
import unicodedata
from datetime import date


def brl(valor: float) -> str:
    """1234.5 -> 'R$ 1.234,50'."""
    s = f"{valor:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def quebras_duras(texto: str) -> str:
    """Mantém as quebras de linha da mensagem ao renderizar como markdown.

    O LLM escreve no estilo WhatsApp (uma ideia por linha); em markdown, uma quebra simples
    vira espaço e as linhas se juntam. Dois espaços no fim da linha forçam a quebra.
    """
    linhas = (linha.rstrip() + "  " if linha.strip() else "" for linha in texto.splitlines())
    return "\n".join(linhas)


def data_br(d: date | None) -> str | None:
    return d.strftime("%d/%m/%Y") if d else None


def sem_acento(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normalizar(texto: str) -> str:
    """Minúsculas, sem acento, hífens colados ('GD-20' -> 'gd20'), pontuação vira espaço."""
    t = sem_acento(texto).lower()
    t = re.sub(r"(?<=\w)-(?=\w)", "", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return t.strip()


def so_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto)


_STOPWORDS = {
    "a",
    "o",
    "as",
    "os",
    "de",
    "da",
    "do",
    "das",
    "dos",
    "e",
    "em",
    "um",
    "uma",
    "para",
    "pra",
    "com",
    "por",
    "no",
    "na",
    "nos",
    "nas",
    "que",
    "qual",
    "quais",
    "tem",
    "voces",
    "vcs",
    "ate",
    "me",
    "meu",
    "minha",
    "modelo",
    "modelos",
    "opcao",
    "opcoes",
}


def radical(token: str) -> str:
    """Stemming bem leve para plurais em pt-BR (violões -> violao, cordas -> corda)."""
    if len(token) > 4 and token.endswith(("oes", "aes")):
        return token[:-3] + "ao"
    if len(token) > 4 and token.endswith("is"):
        return token[:-2] + "l"
    if len(token) > 3 and token.endswith("s"):
        return token[:-1]
    return token


def tokens(texto: str, *, remover_stopwords: bool = False) -> list[str]:
    toks = normalizar(texto).split()
    if remover_stopwords:
        toks = [t for t in toks if t not in _STOPWORDS]
    return [radical(t) for t in toks]
