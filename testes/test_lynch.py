"""Regras de Peter Lynch aplicadas a números reais da CVM."""
import dataclasses

import pytest

from conftest import ITAU, PETROBRAS, WEG
from terminal.configuracao import Configuracao
from terminal.lynch import indicadores, ranking

CFG = Configuracao().lynch


def test_sem_preco_nao_ha_pl_nem_peg_e_voto_fica_sem_dado(empresas):
    a = indicadores.analisar(empresas[PETROBRAS], preco=None, cfg=CFG)
    assert a.pl is None and a.peg is None
    assert a.voto == "SEM DADO"
    assert a.parcial is True


def test_crescimento_composto_do_primeiro_ao_ultimo_ano(empresas):
    weg = empresas[WEG]
    a = indicadores.analisar(weg, preco=None, cfg=CFG)
    esperado = (weg.lucro_anual[2025] / weg.lucro_anual[2020]) ** (1 / 5) - 1
    assert a.crescimento == pytest.approx(esperado)


def test_divida_nao_se_aplica_a_banco(empresas):
    a = indicadores.analisar(empresas[ITAU], preco=None, cfg=CFG)
    assert a.divida_patrimonio is None
    assert "Dívida" not in {c.nome for c in a.criterios}


def test_nota_fica_entre_zero_e_cem_e_mostra_as_contas(empresas):
    for empresa in empresas.values():
        a = indicadores.analisar(empresa, preco=None, cfg=CFG)
        assert a.nota is None or 0 <= a.nota <= 100
        assert all(c.explicacao for c in a.criterios)


def test_prejuizo_nos_doze_meses_nao_tem_pl(empresas):
    # inverte o sinal do número real para representar o mesmo valor como perda
    perda = dataclasses.replace(empresas[WEG], lucro_12m=-empresas[WEG].lucro_12m)
    a = indicadores.analisar(perda, preco=None, cfg=CFG)
    assert a.voto == "REPROVA"


def test_sem_acoes_conferidas_e_dado_insuficiente(empresas):
    sem = dataclasses.replace(empresas[PETROBRAS], acoes=None)
    a = indicadores.analisar(sem, preco=None, cfg=CFG)
    assert a.nota is None and a.categoria == "DADO INSUFICIENTE"


def test_setor_exige_minimo_de_empresas(empresas):
    analises = [indicadores.analisar(e, None, CFG) for e in empresas.values()]
    assert ranking.ranquear_setores(analises, minimo=6) == []
    setores = ranking.ranquear_setores(analises, minimo=1)
    assert [s.mediana for s in setores] == sorted((s.mediana for s in setores), reverse=True)


def test_nome_do_setor_junta_holdings():
    assert ranking.nome_setor("Emp. Adm. Part. - Bancos") == "Bancos"
    assert ranking.nome_setor("Bancos") == "Bancos"


@pytest.mark.parametrize(
    "original",
    ["Construção Civil, Mat. Constr. e Decoração", "Emp. Adm. Part. - Const. Civil, Mat. Const. e Decoração"],
)
def test_grafias_diferentes_da_cvm_viram_um_setor(original):
    assert ranking.nome_setor(original) == "Construção Civil e Materiais"


def test_abreviacao_de_maquinas_vira_o_mesmo_setor():
    assert ranking.nome_setor("Emp. Adm. Part. - Máqs., Equip., Veíc. e Peças") == ranking.nome_setor(
        "Máquinas, Equipamentos, Veículos e Peças")


def test_empresas_sem_setor_principal_nao_formam_setor(empresas):
    analises = [indicadores.analisar(e, None, CFG) for e in empresas.values()]
    misturadas = [dataclasses.replace(a, empresa=dataclasses.replace(a.empresa, setor="Emp. Adm. Part. - Sem Setor Principal"))
                  for a in analises]
    assert ranking.ranquear_setores(misturadas, minimo=1) == []
