"""Pedidos e clientes: carga, verificação de identidade e consulta de status."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import pandas as pd

from emporio_agent import regras
from emporio_agent.config import get_settings
from emporio_agent.data.catalog import Catalogo, get_catalogo
from emporio_agent.formatting import brl, data_br, so_digitos

STATUS_PEDIDO = {
    "pending": "aguardando confirmação do pagamento",
    "confirmed": "pagamento confirmado, em separação",
    "shipped": "enviado",
    "delivered": "entregue",
    "cancelled": "cancelado",
}


def rotulo_pagamento(codigo: str) -> str:
    codigo = (codigo or "").strip().lower()
    if codigo.startswith("credit_"):
        return f"Cartão de crédito em {codigo.split('_', 1)[1]}"
    return {"pix": "PIX", "debit": "Cartão de débito", "boleto": "Boleto bancário"}.get(
        codigo, codigo
    )


@dataclass
class Cliente:
    id: int
    nome: str
    telefone: str
    email: str
    cidade: str

    @property
    def primeiro_nome(self) -> str:
        return self.nome.split()[0]


@dataclass
class Pedido:
    id: int
    cliente_id: int
    data: date
    status: str
    total: float
    pagamento: str
    rastreio: str | None
    previsao_entrega: date | None
    observacoes: str | None
    itens: list[tuple[int, int]] = field(default_factory=list)  # (produto_id, quantidade)


def _txt(v: object) -> str | None:
    return None if pd.isna(v) or not str(v).strip() else str(v).strip()


def _data(v: object) -> date | None:
    s = _txt(v)
    return date.fromisoformat(s) if s else None


class Pedidos:
    def __init__(self, clientes: list[Cliente], pedidos: list[Pedido], catalogo: Catalogo):
        self.clientes = {c.id: c for c in clientes}
        self.pedidos = {p.id: p for p in pedidos}
        self.catalogo = catalogo

    @classmethod
    def carregar(cls, raw_dir: Path | None = None, catalogo: Catalogo | None = None) -> Pedidos:
        raw_dir = raw_dir or get_settings().raw_dir
        catalogo = catalogo or get_catalogo()
        cdf = pd.read_csv(raw_dir / "customers.csv", dtype=str)
        odf = pd.read_csv(raw_dir / "orders.csv", dtype=str)
        idf = pd.read_csv(raw_dir / "order_items.csv", dtype=str)

        clientes = [
            Cliente(
                int(r.customer_id),
                r.name.strip(),
                r.phone.strip(),
                r.email.strip().lower(),
                r.city.strip(),
            )
            for r in cdf.itertuples(index=False)
        ]
        itens: dict[int, list[tuple[int, int]]] = {}
        for r in idf.itertuples(index=False):
            itens.setdefault(int(r.order_id), []).append((int(r.product_id), int(r.quantity)))
        pedidos = [
            Pedido(
                id=int(r.order_id),
                cliente_id=int(r.customer_id),
                data=date.fromisoformat(r.order_date.strip()),
                status=r.status.strip(),
                total=float(r.total_brl),
                pagamento=r.payment_method.strip(),
                rastreio=_txt(r.tracking_code),
                previsao_entrega=_data(r.estimated_delivery),
                observacoes=_txt(r.notes),
                itens=itens.get(int(r.order_id), []),
            )
            for r in odf.itertuples(index=False)
        ]
        return cls(clientes, pedidos, catalogo)

    # ------------------------------------------------------------ identidade
    def identificar(self, contato: str) -> list[Cliente]:
        """Acha clientes por e-mail (exato) ou telefone (últimos 8-9 dígitos)."""
        contato = (contato or "").strip()
        if "@" in contato:
            return [c for c in self.clientes.values() if c.email == contato.lower()]
        dig = so_digitos(contato)
        if len(dig) < 8:
            return []
        sufixo = dig[-9:] if len(dig) >= 9 else dig[-8:]
        return [c for c in self.clientes.values() if so_digitos(c.telefone).endswith(sufixo)]

    # -------------------------------------------------------------- consulta
    def _detalhar(self, p: Pedido, hoje: date) -> dict:
        itens = []
        for pid, qtd in p.itens:
            prod = self.catalogo.por_id.get(pid)
            itens.append(
                {"produto_id": pid, "produto": prod.nome if prod else f"#{pid}", "quantidade": qtd}
            )
        d: dict = {
            "numero_pedido": p.id,
            "data_compra": data_br(p.data),
            "status": STATUS_PEDIDO.get(p.status, p.status),
            "itens": itens,
            "total_pago": brl(p.total),
            "forma_pagamento": rotulo_pagamento(p.pagamento),
        }
        if p.rastreio:
            d["codigo_rastreio"] = p.rastreio
        if p.previsao_entrega:
            d["previsao_entrega"] = data_br(p.previsao_entrega)
        if p.observacoes:
            d["observacoes"] = p.observacoes
        d["prazos"] = self._prazos(p, hoje)
        return d

    @staticmethod
    def _prazos(p: Pedido, hoje: date) -> dict:
        """Situação do pedido frente às regras de prazo do manual (§4.1, §4.2, §8.1)."""
        if p.status == "cancelled":
            return {"observacao": "Pedido cancelado: não há troca/devolução a aplicar."}
        prazos: dict = {"dias_desde_compra": (hoje - p.data).days}
        lim_defeito = (hoje - p.data).days <= regras.TROCA_DEFEITO_DIAS
        prazos["troca_por_defeito_na_loja (30 dias da compra)"] = (
            "dentro do prazo" if lim_defeito else "prazo encerrado — acionar garantia"
        )
        if p.status == "delivered" and p.previsao_entrega:
            dias_receb = (hoje - p.previsao_entrega).days
            prazos["dias_desde_recebimento_estimado"] = dias_receb
            prazos["base_recebimento"] = (
                "data prevista de entrega (o sistema não registra a data real)"
            )
            prazos["arrependimento (7 dias do recebimento)"] = (
                "dentro do prazo" if dias_receb <= regras.ARREPENDIMENTO_DIAS else "prazo encerrado"
            )
            prazos["troca_por_preferencia (7 dias)"] = (
                "dentro do prazo"
                if dias_receb <= regras.TROCA_PREFERENCIA_DIAS
                else "prazo encerrado"
            )
            prazos["garantia_legal (90 dias do recebimento)"] = (
                "vigente"
                if dias_receb <= regras.GARANTIA_LEGAL_DIAS
                else "encerrada — garantia do fabricante"
            )
        else:
            prazos["arrependimento (7 dias do recebimento)"] = (
                "ainda não começou a contar (pedido não entregue)"
            )
            if p.status == "shipped" and p.previsao_entrega and p.previsao_entrega < hoje:
                prazos["alerta"] = (
                    f"Entrega atrasada: previsão era {data_br(p.previsao_entrega)} "
                    f"({(hoje - p.previsao_entrega).days} dias atrás). Encaminhar para a equipe."
                )
            elif p.status in {"pending", "confirmed"} and (hoje - p.data).days > 7:
                prazos["alerta"] = (
                    f"Pedido parado em '{STATUS_PEDIDO[p.status]}' há {(hoje - p.data).days} dias. "
                    "Encaminhar para a equipe."
                )
        return prazos

    def consultar(self, contato: str, numero_pedido: int | None, hoje: date) -> dict:
        clientes = self.identificar(contato)
        if not clientes:
            return {
                "verificado": False,
                "mensagem": "Não encontrei cadastro com esse telefone/e-mail. Peça para o cliente "
                "conferir o contato usado na compra.",
            }
        if len(clientes) > 1:
            return {
                "verificado": False,
                "mensagem": "Esse contato está associado a mais de um cadastro. Peça o telefone "
                "usado na compra para confirmar a identidade.",
            }
        cliente = clientes[0]
        meus = sorted(
            (p for p in self.pedidos.values() if p.cliente_id == cliente.id),
            key=lambda p: p.data,
            reverse=True,
        )
        base = {
            "verificado": True,
            "cliente_primeiro_nome": cliente.primeiro_nome,
            "cidade": cliente.cidade,
        }
        if numero_pedido is not None:
            pedido = next((p for p in meus if p.id == numero_pedido), None)
            if not pedido:
                # Não revela se o pedido existe para outro cliente.
                return base | {
                    "mensagem": f"Não encontrei o pedido {numero_pedido} vinculado a este cadastro.",
                    "pedidos_do_cliente": [p.id for p in meus],
                }
            return base | {"pedido": self._detalhar(pedido, hoje)}
        if not meus:
            return base | {"mensagem": "Não há pedidos neste cadastro."}
        return base | {"pedidos": [self._detalhar(p, hoje) for p in meus]}

    # -------------------------------------------------------- qualidade dados
    def relatorio_qualidade(self, hoje: date) -> list[tuple[str, str]]:
        r: list[tuple[str, str]] = []
        divergentes = []
        nao_vendaveis = []
        for p in self.pedidos.values():
            soma = sum(
                self.catalogo.por_id[pid].preco * q
                for pid, q in p.itens
                if pid in self.catalogo.por_id
            )
            if abs(soma - p.total) > 0.01:
                divergentes.append(f"#{p.id} (itens {brl(soma)} × total {brl(p.total)})")
            for pid, _ in p.itens:
                prod = self.catalogo.por_id.get(pid)
                if prod and prod.status != "active":
                    nao_vendaveis.append(f"#{p.id} → produto {pid} ({prod.status})")
        if divergentes:
            r.append(
                (
                    "Pedidos com total ≠ soma dos itens (vale o total cobrado)",
                    "; ".join(divergentes),
                )
            )
        if nao_vendaveis:
            r.append(("Pedidos com produto hoje não ativo", "; ".join(nao_vendaveis)))
        emails: dict[str, list[int]] = {}
        for c in self.clientes.values():
            emails.setdefault(c.email, []).append(c.id)
        dup = [f"{e} → clientes {ids}" for e, ids in emails.items() if len(ids) > 1]
        if dup:
            r.append(("E-mail repetido em mais de um cliente (pedir telefone)", "; ".join(dup)))
        atrasados = [
            f"#{p.id}"
            for p in self.pedidos.values()
            if p.status == "shipped" and p.previsao_entrega and p.previsao_entrega < hoje
        ]
        if atrasados:
            r.append(
                (f"Enviados com previsão vencida (ref. {data_br(hoje)})", ", ".join(atrasados))
            )
        sem_data = [f"#{p.id}" for p in self.pedidos.values() if p.status == "delivered"]
        r.append(("Entregues sem data real de entrega (usa a previsão)", ", ".join(sem_data)))
        return r


@lru_cache
def get_pedidos() -> Pedidos:
    return Pedidos.carregar()
