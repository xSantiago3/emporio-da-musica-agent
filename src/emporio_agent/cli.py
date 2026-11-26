"""Linha de comando: `emporio chat`, `emporio ui` e `emporio dados`."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from emporio_agent.config import get_settings, hoje
from emporio_agent.formatting import quebras_duras

if hasattr(sys.stdout, "reconfigure"):  # acentos e emojis no console do Windows
    sys.stdout.reconfigure(encoding="utf-8")

app = typer.Typer(add_completion=False, help="Agente de atendimento da Empório da Música.")
console = Console()


@app.callback()
def _main() -> None:
    """Agente de atendimento da Empório da Música."""


def _mostrar_ferramentas(resposta, completo: bool = False) -> None:
    from emporio_agent.service import resumo_args

    for c in resposta.ferramentas:
        console.print(f"  [dim]🔧 {c.nome}({resumo_args(c.argumentos)})[/]")
        if completo:
            console.print(
                f"  [dim]   ↳ {c.resultado[:600]}{'…' if len(c.resultado) > 600 else ''}[/]"
            )


@app.command()
def chat(
    sessao: str = typer.Option(None, "--sessao", "-s", help="Id de uma conversa para retomar."),
    debug: bool = typer.Option(False, "--debug", "-d", help="Mostra as ferramentas chamadas."),
) -> None:
    """Conversa com o assistente no terminal (o histórico fica salvo por sessão)."""
    from emporio_agent.service import Atendente, chaves_faltando

    settings = get_settings()
    console.print(
        Panel.fit(
            "[bold]Empório da Música[/] — assistente virtual [bold]Tom[/]\n"
            "[dim]/novo nova conversa · /sair encerrar[/]",
            border_style="yellow",
        )
    )
    faltando = chaves_faltando()
    if faltando:
        console.print(
            f"[red]Defina a chave do modelo {settings.llm_model} ({' ou '.join(faltando)}). "
            "Configure o arquivo .env (veja .env.example).[/]"
        )
        raise typer.Exit(1)

    with console.status("Carregando o agente..."):
        atendente = Atendente()
    sessao = sessao or Atendente.nova_sessao()
    console.print(
        f"[dim]modelo: {settings.llm_model} · sessão: {sessao} · hoje: {hoje():%d/%m/%Y}[/]\n"
    )

    for pergunta, resp in atendente.turnos(sessao):  # conversa retomada
        console.print(f"[bold cyan]Você:[/] {pergunta}")
        if debug:
            _mostrar_ferramentas(resp)
        console.print("[bold yellow]Tom:[/]", Markdown(quebras_duras(resp.texto)), "")

    while True:
        try:
            texto = Prompt.ask("[bold cyan]Você[/]").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not texto:
            continue
        if texto.lower() in {"/sair", "sair", "/exit", "/quit"}:
            break
        if texto.lower() == "/novo":
            sessao = Atendente.nova_sessao()
            console.print(f"[dim]nova sessão: {sessao}[/]\n")
            continue
        with console.status("Tom está digitando..."):
            resp = atendente.responder(sessao, texto)
        if debug:
            _mostrar_ferramentas(resp, completo=True)
        if resp.erro:
            console.print(f"[red dim]erro: {resp.erro}[/]")
        console.print("[bold yellow]Tom:[/]", Markdown(quebras_duras(resp.texto)), "")
    console.print(f"[dim]Até mais! Para retomar: emporio chat --sessao {sessao}[/]")


@app.command()
def ui(porta: int = typer.Option(8501, help="Porta do servidor Streamlit.")) -> None:
    """Abre a interface web (Streamlit)."""
    app_path = Path(__file__).parent / "ui" / "streamlit_app.py"
    subprocess.run(
        [sys.executable, "-m", "streamlit", "run", str(app_path), "--server.port", str(porta)],
        check=False,
    )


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
