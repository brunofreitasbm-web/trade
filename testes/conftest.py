import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
DADOS = RAIZ / "testes" / "dados"
GRAVACOES = RAIZ / "testes" / "gravacoes"

PETROBRAS = "33.000.167/0001-01"
ITAU = "60.872.504/0001-23"
WEG = "84.429.695/0001-11"
MAGALU = "47.960.950/0001-21"
VALE = "33.592.510/0001-54"
BRASIL = "00.000.000/0001-91"
ENEVA = "04.423.567/0001-21"
TIM = "02.421.421/0001-11"
ABC = "28.195.667/0001-06"


@pytest.fixture(scope="session")
def empresas():
    from terminal.lynch import cvm

    return {e.cnpj: e for e in cvm.carregar(DADOS / "cvm")}
