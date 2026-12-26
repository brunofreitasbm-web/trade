"""Os cinco votos além de Lynch, sobre balanços e cotações reais."""
import dataclasses
import statistics

import pytest

from conftest import DADOS, GRAVACOES, ITAU, WEG
from terminal.estrategias import baixa_volatilidade, greenblatt, momentum, piotroski, qualidade, tendencia, votos
from terminal.historico import fundamentos, precos_b3

APROVA, REPROVA, SEM = "APROVA", "REPROVA", "SEM DADO"


@pytest.fixture(scope="module")
def base():
    return fundamentos.carregar(DADOS / "cvm")


@pytest.fixture(scope="module")
def serie():
    amostra = GRAVACOES / "cotahist.txt"
    if not amostra.exists():
        pytest.skip("rode: python testes/baixar_gravacoes.py --b3")
    pregoes = precos_b3.pregoes(amostra.read_text(encoding="latin-1").splitlines(), {"WEGE3"})["WEGE3"]
    return [(p.data, p.fechamento) for p in pregoes]


def test_piotroski_conta_os_nove_sinais(base):
    atual, anterior = base[WEG].exercicios[2024], base[WEG].exercicios[2023]
    pontos, avaliados = piotroski.pontuar(atual, anterior)
    assert avaliados == 9 and 0 <= pontos <= 9
    sinais = piotroski.sinais(atual, anterior)
    assert sinais["lucro positivo"] is True
    assert sinais["caixa maior que o lucro"] is (atual.caixa_operacional > atual.lucro)
    assert sinais["giro do ativo maior"] is (atual.receita / atual.ativo > anterior.receita / anterior.ativo)


def test_desdobramento_nao_conta_como_emissao_de_acoes(base):
    anterior = base[WEG].exercicios[2023]
    dobrado = dataclasses.replace(base[WEG].exercicios[2024], acoes=anterior.acoes * 2)  # como em 2021
    assert piotroski.sinais(dobrado, anterior)["sem emissão de ações"] is False
    assert piotroski.sinais(dobrado, anterior, fator=2.0)["sem emissão de ações"] is True


def test_piotroski_de_banco_fica_sem_dado(base):
    e = base[ITAU].exercicios
    assert piotroski.votar(e[2024], e[2023]) == SEM
    assert piotroski.votar(e[2024], None) == SEM


def test_qualidade_usa_caixa_livre_e_na_falta_o_lucro_operacional(base):
    e = base[WEG].exercicios[2024]
    assert qualidade.medida(e) == pytest.approx((e.caixa_operacional - e.investimento) / e.ativo)
    assert qualidade.medida(dataclasses.replace(e, investimento=None)) == pytest.approx(e.ebit / e.ativo)
    assert qualidade.medida(base[ITAU].exercicios[2024], financeira=True) is None


def test_formula_magica_exclui_bancos_e_eletricas(base):
    weg = base[WEG].exercicios[2024]
    rendimento, retorno = greenblatt.medidas(weg, valor_mercado=200e9, financeira=False, setor=base[WEG].setor)
    assert rendimento == pytest.approx(weg.ebit / (200e9 + weg.divida - weg.caixa))
    assert retorno == pytest.approx(weg.ebit / (weg.ativo_circulante - weg.passivo_circulante + weg.imobilizado))
    assert greenblatt.medidas(weg, 200e9, financeira=True, setor="Bancos") is None
    assert greenblatt.medidas(weg, 200e9, financeira=False, setor="Energia Elétrica") is None


def test_momentum_e_volatilidade_sobre_cotacoes(serie):
    data = serie[-1][0]
    assert momentum.retorno(serie, data) == pytest.approx(serie[-1][1] / serie[-253][1] - 1)
    variacoes = [b[1] / a[1] - 1 for a, b in zip(serie[-253:], serie[-252:])]
    assert baixa_volatilidade.oscilacao(serie, data) == pytest.approx(statistics.stdev(variacoes))


def test_sem_um_ano_de_cotacoes_ou_com_evento_incerto_nao_ha_medida(serie):
    data = serie[-1][0]
    assert momentum.retorno(serie[-100:], data) is None
    assert momentum.retorno(serie, data, incertos={serie[-20][0]}) is None
    assert baixa_volatilidade.oscilacao(serie, data, incertos={serie[-20][0]}) is None


def test_tendencia_compara_com_a_media_de_dez_fechamentos_mensais(serie):
    fim_de_mes = {d[:7]: p for d, p in serie}
    ultimos = [fim_de_mes[m] for m in sorted(fim_de_mes)[-10:]]
    assert tendencia.em_alta(serie, serie[-1][0]) is (serie[-1][1] > sum(ultimos) / 10)
    assert tendencia.em_alta(serie[-60:], serie[-1][0]) is None


def test_corte_aprova_a_melhor_fracao_e_ignora_quem_nao_tem_medida():
    medidas = {"a": 3.0, "b": 2.0, "c": 1.0, "d": None}
    assert votos.por_corte(medidas, 0.34) == {"a": APROVA, "b": REPROVA, "c": REPROVA, "d": SEM}
    assert votos.por_corte(medidas, 0.34, maior_melhor=False)["c"] == APROVA


def test_compra_exige_lynch_e_quatro_votos():
    base_de_votos = {"lynch": APROVA, "greenblatt": APROVA, "piotroski": APROVA, "qualidade": APROVA,
                     "momentum": REPROVA, "volatilidade": SEM}
    assert votos.aprovado(base_de_votos, minimo=4)
    assert not votos.aprovado(base_de_votos | {"qualidade": SEM}, minimo=4)
    assert not votos.aprovado(base_de_votos | {"lynch": REPROVA, "momentum": APROVA}, minimo=4)
