"""Motor do teste histórico: execução sem olhar o futuro, custos e datas de entrega."""
import pytest

from conftest import DADOS, GRAVACOES, WEG
from terminal.configuracao import Configuracao
from terminal.historico import fundamentos, motor, precos_b3

# seis pregões reais da WEGE3, março de 2021
DIAS = ["2021-03-01", "2021-03-02", "2021-03-03", "2021-03-04", "2021-03-05", "2021-03-08"]
PRECOS = [78.0, 77.06, 77.0, 73.23, 73.04, 69.15]
SERIES = {"WEGE3": list(zip(DIAS, PRECOS))}
CARTEIRAS = [(DIAS[0], ["WEGE3"])]
SEMPRE = lambda codigo, data: True


def rodar(sinal=SEMPRE, freio=lambda d: True, custo=0.001, vagas=1, carteiras=CARTEIRAS):
    return motor.simular(SERIES, carteiras, DIAS, sinal, freio, custo, vagas)


def test_compra_so_no_pregao_seguinte_ao_sinal():
    r = rodar()
    assert r.curva[0] == (DIAS[0], 1.0) and r.curva[1] == (DIAS[1], pytest.approx(0.999))
    assert r.curva[-1][1] == pytest.approx(0.999 * 69.15 / 77.06)
    assert r.compras == 1 and r.vendas == 0


def test_perda_do_sinal_vende_no_pregao_seguinte_e_cobra_custo():
    r = rodar(sinal=lambda c, d: d < DIAS[2])
    assert r.curva[-1][1] == pytest.approx(0.999 * (73.23 / 77.06) * 0.999)
    assert r.vendas == 1


def test_freio_de_mercado_impede_novas_compras_mas_nao_vende():
    assert rodar(freio=lambda d: False).curva[-1][1] == 1.0
    r = rodar(freio=lambda d: d == DIAS[0])
    assert r.compras == 1 and r.vendas == 0


def test_carteira_pequena_nao_concentra_tudo():
    r = rodar(vagas=5, custo=0)
    assert r.curva[2][1] == pytest.approx(1 + (77.0 / 77.06 - 1) / 5)


def test_sair_da_carteira_na_revisao_vende():
    r = rodar(carteiras=[(DIAS[0], ["WEGE3"]), (DIAS[2], [])])
    assert r.vendas == 1 and r.curva[-1][1] == r.curva[3][1]  # fora do mercado, o valor não muda


def test_resumo_da_curva():
    resumo = motor.resumir([("2021-01-04", 1.0), ("2022-01-04", 1.21), ("2023-01-04", 0.968)])
    assert resumo["retorno_total"] == pytest.approx(-0.032)
    assert resumo["retorno_anual"] == pytest.approx(0.968 ** 0.5 - 1, rel=1e-3)
    assert resumo["maior_queda"] == pytest.approx(0.968 / 1.21 - 1)


@pytest.fixture(scope="module")
def base():
    return fundamentos.carregar(DADOS / "cvm")


@pytest.mark.parametrize("data, ano", [("2025-02-25", 2023), ("2025-02-26", 2024), ("2026-02-01", 2024)])
def test_balanco_so_vale_depois_de_entregue(base, data, ano):
    assert motor.exercicio_vigente(base[WEG], data).ano == ano


def test_depois_de_abril_balanco_velho_nao_serve(base):
    so_antigos = type(base[WEG])(**{**vars(base[WEG]),
                                   "exercicios": {a: e for a, e in base[WEG].exercicios.items() if a <= 2023}})
    assert motor.exercicio_vigente(so_antigos, "2025-03-31").ano == 2023
    assert motor.exercicio_vigente(so_antigos, "2025-05-02") is None


@pytest.fixture(scope="module")
def mercado():
    amostra = GRAVACOES / "cotahist.txt"
    if not amostra.exists():
        pytest.skip("rode: python testes/baixar_gravacoes.py --b3")
    return motor.Mercado(precos_b3.pregoes(amostra.read_text(encoding="latin-1").splitlines()))


def test_votos_de_uma_data_nao_mudam_com_cotacoes_futuras(base, mercado):
    data = mercado.calendario[-60]
    ate_a_data = motor.Mercado({c: [p for p in s if p.data <= data] for c, s in mercado.pregoes.items()})
    cfg = Configuracao()
    completo = motor.votar(base, mercado, data, cfg)
    assert completo == motor.votar(base, ate_a_data, data, cfg)
    voto = completo[WEG]
    assert voto.codigo == "WEGE3" and set(voto.votos) == {"lynch", "greenblatt", "piotroski", "qualidade",
                                                          "momentum", "volatilidade"}
    assert voto.votos["momentum"] != "SEM DADO"


def test_datas_de_revisao_sao_o_ultimo_pregao_de_abril_agosto_e_dezembro():
    calendario = ["2021-04-29", "2021-04-30", "2021-05-03", "2021-08-31", "2021-09-01", "2021-12-30", "2022-01-03"]
    assert motor.datas_de_revisao(calendario) == ["2021-04-30", "2021-08-31", "2021-12-30"]


def test_relatorio_compara_variantes_com_o_indice(base, mercado):
    from terminal.historico import teste_historico

    r = teste_historico.executar(base, mercado, Configuracao(), inicio="2025-12-01")
    nomes = [v["nome"] for v in r["variantes"]]
    assert "BOVA11 (índice)" in nomes and "Todas as ações líquidas" in nomes
    assert len([v for v in r["variantes"] if v["grupo"] == "Regra completa"]) == 6
    assert r["revisoes"] and r["de"] >= "2025-12-01" and r["ate"] == mercado.calendario[-1]
    for v in r["variantes"]:
        assert v["curva"] and set(v["periodos"]) <= {"Todo o período", "Até 2023", "2024 em diante"}


def test_veto_impede_compra_nova_mas_nao_vende():
    r = motor.simular(SERIES, CARTEIRAS, DIAS, SEMPRE, lambda d: True, 0.0, 1, veto=lambda c, d: True)
    assert r.compras == 0
    r = motor.simular(SERIES, CARTEIRAS, DIAS, SEMPRE, lambda d: True, 0.0, 1, veto=lambda c, d: d > DIAS[0])
    assert r.compras == 1 and r.vendas == 0
