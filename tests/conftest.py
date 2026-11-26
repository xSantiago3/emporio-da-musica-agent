from datetime import date

import pytest

from emporio_agent.data.catalog import Catalogo
from emporio_agent.data.orders import Pedidos

# Data de referência fixa: os testes não podem depender do dia em que rodam.
HOJE = date(2026, 3, 25)


@pytest.fixture(scope="session")
def catalogo() -> Catalogo:
    return Catalogo.carregar()


@pytest.fixture(scope="session")
def pedidos(catalogo) -> Pedidos:
    return Pedidos.carregar(catalogo=catalogo)
