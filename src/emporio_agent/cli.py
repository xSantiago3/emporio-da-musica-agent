"""Linha de comando: `emporio dados` (relatório de qualidade) e `emporio chat`."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table

from emporio_agent.config import hoje

app = typer.Typer(add_completion=False, help="Agente de atendimento da Empório da Música.")
console = Console()


@app.callback()
def _main() -> None:
    """Agente de atendimento da Empório da Música."""


@app.command()
def dados() -> None:
    """Mostra o relatório de qualidade/tratamento dos dados da loja."""
    from emporio_agent.data.catalog import get_catalogo
    from emporio_agent.data.orders import get_pedidos

    cat = get_catalogo()
    ped = get_pedidos()
    console.print(
        f"[bold]Catálogo:[/] {len(cat.produtos)} produtos, "
        f"{sum(p.vendavel for p in cat.produtos)} à venda · "
        f"[bold]Pedidos:[/] {len(ped.pedidos)} · [bold]Clientes:[/] {len(ped.clientes)}"
    )
    tabela = Table(title="Achados e tratamento aplicado", show_lines=True)
    tabela.add_column("Achado", style="bold")
    tabela.add_column("Itens")
    for achado, itens in cat.relatorio_qualidade() + ped.relatorio_qualidade(hoje()):
        tabela.add_row(achado, itens)
    console.print(tabela)


if __name__ == "__main__":
    app()
