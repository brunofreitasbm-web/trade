"""Leitura das respostas oficiais gravadas e regra de vento por setor."""
import datetime as dt
import json

import pytest

from conftest import DADOS
from terminal.indicadores import coleta, vento

PASTA = DADOS / "indicadores"
HOJE = dt.date(2026, 12, 26)


def bruto(nome):
    return json.loads((PASTA / nome).read_text(encoding="utf-8"))


def test_bcb_em_ordem_e_sem_datas_futuras():
    serie = coleta.ler_sgs(bruto("sgs_432.json"), ate=HOJE)
    assert serie == sorted(serie)
    assert serie[-1] == (dt.date(2026, 12, 26), 13.75)


def test_ibge_mensal():
    serie = coleta.ler_ibge(bruto("ibge_6381.json"))
    assert serie[-1] == (dt.date(2026, 10, 1), 5.1)


def test_focus_usa_a_mediana_mais_recente():
    serie = coleta.ler_focus(bruto("focus_selic.json"))
    assert serie == sorted(serie) and len(serie) > 30
    assert serie[-1][1] == 12.75


def test_comexstat_vem_desordenado_e_sai_ordenado():
    serie = coleta.ler_comexstat(bruto("comex_2601.json"), "metricKG")
    assert serie == sorted(serie)
    assert serie[-1][0] == dt.date(2026, 11, 1)


def test_arquivo_do_ons_soma_os_subsistemas():
    texto = (
        "id_subsistema;nom_subsistema;ear_data;ear_max_subsistema;ear_verif_subsistema_mwmes;ear_verif_subsistema_percentual\n"
        "NE;NORDESTE;2026-12-24;51616.053;30165.378;58.4419\n"
        "N ;NORTE;2026-12-24;15596.595;6549.841;41.9953\n"
        "SE;SUDESTE;2026-12-24;200339.189;123002.617;61.3972\n"
        "S ;SUL;2026-12-24;19907.678;17253.047;86.6653\n"
    )  # linhas reais do arquivo de 2026
    (data, valor), = coleta.ler_ons_reservatorios(texto)
    assert data == dt.date(2026, 12, 24)
    assert valor == pytest.approx(100 * (30165.378 + 6549.841 + 123002.617 + 17253.047)
                                  / (51616.053 + 15596.595 + 200339.189 + 19907.678))


def test_tendencia_compara_com_o_periodo_anterior():
    serie = coleta.ler_sgs(bruto("sgs_13522.json"), ate=HOJE)
    anteriores = [v for _, v in serie[-4:-1]]
    esperado = serie[-1][1] - sum(anteriores) / 3
    sinal = 0 if abs(esperado) < 0.1 else (1 if esperado > 0 else -1)
    assert vento.tendencia(serie, "recente", em_pontos=True, tolerancia=0.01) == sinal


def test_tendencia_anual_precisa_do_mesmo_mes_do_ano_anterior():
    serie = coleta.ler_ibge(bruto("ibge_8888.json"))
    assert vento.tendencia(serie, "ano", em_pontos=False, tolerancia=0.01) in (-1, 0, 1)
    assert vento.tendencia(serie[-6:], "ano", em_pontos=False, tolerancia=0.01) is None


def test_dado_vencido_nao_conta():
    serie = coleta.ler_ibge(bruto("ibge_6381.json"))
    assert vento.vencido(serie, prazo_dias=100, hoje=HOJE) is False
    assert vento.vencido(serie, prazo_dias=100, hoje=dt.date(2027, 6, 1)) is True


@pytest.mark.parametrize(
    "votos, esperado",
    [
        ([-1, -1, 1], vento.CONTRA),
        ([1, 1, -1], vento.A_FAVOR),
        ([-1, -1, 1, 1], vento.NEUTRO),
        ([-1, -1], vento.SEM_DADO),
        ([-1, -1, None], vento.SEM_DADO),
    ],
)
def test_vento_do_setor_exige_maioria_e_tres_validos(votos, esperado):
    assert vento.combinar(votos, minimo=3) == esperado


def test_catalogo_esta_completo():
    from terminal.indicadores import catalogo

    itens = catalogo.carregar()
    assert len({i.id for i in itens}) == len(itens) >= 15
    assert all(i.nome and i.fonte and i.motivo is not None and i.prazo_dias > 0 for i in itens)
    assert all(d in (-1, 1) for i in itens for d in i.setores.values())


def test_no_passado_so_vale_o_que_ja_tinha_sido_divulgado():
    serie = coleta.ler_ibge(bruto("ibge_6381.json"))
    data = dt.date(2026, 10, 15)
    conhecida = vento.conhecida_em(serie, data, atraso_dias=65)
    assert conhecida and conhecida[-1][0] <= data - dt.timedelta(days=65)
    assert conhecida == serie[:len(conhecida)] and len(conhecida) < len(serie)


def test_todo_indicador_informa_o_atraso_de_divulgacao():
    from terminal.indicadores import catalogo

    assert all(0 <= i.atraso_dias <= i.prazo_dias for i in catalogo.carregar())
