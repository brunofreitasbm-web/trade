"""Ajuste de desdobramentos e grupamentos, com cotações reais da B3 (poucos pregões transcritos)."""
import pytest

from terminal.historico import ajustes
from terminal.historico.ajustes import Pregao

# WEGE3 (ON NM): desdobramento 1:2 em 28/04/2021
WEG = [Pregao("2021-04-27", 74.02, "ON      NM"), Pregao("2021-04-28", 36.50, "ON  EB  NM")]
# MGLU3: desdobramento 1:4 em 14/10/2020
MGLU = [Pregao("2020-10-13", 104.00, "ON      NM"), Pregao("2020-10-14", 25.59, "ON  EB  NM")]
# WEGE3: dias "ex" de dividendo e de juros, sem mudança na quantidade de ações
PROVENTOS = [Pregao("2020-02-21", 49.80, "ON      NM"), Pregao("2020-02-26", 46.83, "ON  ED  NM")]


@pytest.mark.parametrize("pregoes, fator", [(WEG, 2.0), (MGLU, 4.0)])
def test_desdobramento_marcado_pela_b3_vira_fator_inteiro(pregoes, fator):
    assert ajustes.eventos(pregoes) == {pregoes[1].data: fator}


def test_dividendo_nao_e_tratado_como_desdobramento():
    assert ajustes.eventos(PROVENTOS) == {}


def test_salto_sem_marca_nao_e_ajustado():
    sem_marca = [WEG[0], Pregao(WEG[1].data, WEG[1].fechamento, "ON      NM")]
    assert ajustes.eventos(sem_marca) == {}


def test_proporcao_que_nao_se_identifica_fica_incerta():
    # a marca de bonificação com o preço do dia "ex" de dividendo trocado pelo de outro dia real: 74,02 -> 49,80
    incerto = [WEG[0], Pregao(WEG[1].data, PROVENTOS[0].fechamento, "ON  EB  NM")]
    assert ajustes.eventos(incerto) == {WEG[1].data: None}


def test_serie_ajustada_elimina_o_degrau():
    ajustada = ajustes.ajustar(WEG)
    assert ajustada == [("2021-04-27", pytest.approx(37.01)), ("2021-04-28", 36.50)]
