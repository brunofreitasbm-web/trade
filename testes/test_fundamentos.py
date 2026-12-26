"""Balanços por exercício, com a data em que a CVM os recebeu (recortes reais)."""
import pytest

from conftest import DADOS, ITAU, TIM, WEG
from terminal.historico import fundamentos


@pytest.fixture(scope="module")
def base():
    return fundamentos.carregar(DADOS / "cvm")


def test_um_registro_por_exercicio_com_data_de_entrega(base):
    weg = base[WEG].exercicios
    assert sorted(weg) == list(range(2021, 2026))
    for ano, e in weg.items():
        assert e.recebido.startswith(str(ano + 1))


def test_contas_de_uma_industria(base):
    weg = base[WEG].exercicios[2024]
    assert weg.receita == pytest.approx(37_987_000e3, rel=0.01)
    assert weg.ebit > weg.lucro > 0
    assert weg.ativo > weg.ativo_circulante > weg.passivo_circulante > 0
    assert weg.caixa > 0 and weg.imobilizado > 0 and weg.lucro_bruto > 0
    assert weg.caixa_operacional > weg.investimento > 0
    assert weg.acoes == pytest.approx(4.2e9, rel=0.02)


def test_banco_nao_tem_divida_nem_capital_de_giro(base):
    itau = base[ITAU]
    assert itau.financeira
    e = itau.exercicios[2024]
    assert e.divida is None and e.ativo_circulante is None and e.lucro == pytest.approx(41_085_000e3, rel=0.02)


def test_consolidado_zerado_usa_o_individual(base):
    assert base[TIM].exercicios[2025].lucro == 4_311_984_000


def test_codigos_de_negociacao(base):
    assert base[WEG].codigos == ("WEGE3",)


# formulário de referência da WEG: (data de aprovação, ações integralizadas)
CAPITAL_WEG = [("2021-04-27", 4_197_317_998), ("2015-03-31", 1_614_353_076), ("2018-04-24", 2_098_658_999)]


@pytest.mark.parametrize("data, acoes", [("2017-12-31", 1_614_353_076), ("2020-12-31", 2_098_658_999),
                                         ("2021-12-31", 4_197_317_998), ("2014-12-31", None)])
def test_quantidade_de_acoes_na_data_nao_usa_aprovacao_futura(data, acoes):
    assert fundamentos.acoes_na_data(CAPITAL_WEG, data) == acoes
