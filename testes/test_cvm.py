"""Leitura dos arquivos oficiais da CVM (recortes reais)."""
import shutil
import zipfile

import pytest

from conftest import ABC, BRASIL, DADOS, ENEVA, ITAU, MAGALU, PETROBRAS, TIM, VALE, WEG
from terminal.lynch import cvm


def test_empresas_com_codigos(empresas):
    assert set(empresas) == {PETROBRAS, ITAU, WEG, MAGALU, VALE, BRASIL, ENEVA, ABC, TIM}
    assert empresas[PETROBRAS].codigos == ("PETR3", "PETR4")
    assert empresas[WEG].codigos == ("WEGE3",)


def test_lucro_do_controlador_em_reais(empresas):
    assert empresas[PETROBRAS].lucro_anual[2025] == pytest.approx(110_129_000e3)
    assert empresas[ITAU].lucro_anual[2025] == pytest.approx(44_857_000e3)


def test_historico_de_seis_anos(empresas):
    assert sorted(empresas[PETROBRAS].lucro_anual) == list(range(2020, 2026))


def test_doze_meses_usa_o_trimestral(empresas):
    petrobras = empresas[PETROBRAS]
    # anual 2025 + 9 meses de 2026 - 9 meses de 2025
    assert petrobras.lucro_12m == pytest.approx((110_129_000 + 124_858_000 - 94_566_000) * 1e3)
    assert petrobras.data_balanco == "2026-09-30"


def test_acoes_conferidas_por_segunda_fonte(empresas):
    assert empresas[PETROBRAS].acoes == 12_888_732_761
    assert all(e.acoes for e in empresas.values())


def test_sem_lucro_por_acao_confere_com_o_formulario_de_referencia(empresas):
    brasil = empresas[BRASIL]
    assert brasil.lpa_anual is None or brasil.lpa_anual > 0
    assert brasil.acoes == pytest.approx(5_730_834_040, rel=0.02)


def test_quantidade_em_milhares_vira_unidades(empresas):
    assert empresas[ENEVA].acoes > 1e9


def test_banco_nao_tem_divida_nem_estoque(empresas):
    itau = empresas[ITAU]
    assert itau.financeira is True
    assert itau.divida is None and itau.estoques is None
    assert itau.patrimonio > 0


def test_industria_tem_divida_e_patrimonio_do_controlador(empresas):
    petrobras = empresas[PETROBRAS]
    assert petrobras.financeira is False
    assert petrobras.divida > 0 and petrobras.patrimonio > 0 and petrobras.estoques > 0


def test_pasta_sem_arquivos_explica_o_motivo(tmp_path):
    from terminal.lynch import cvm

    with pytest.raises(cvm.DadosIndisponiveis, match="CVM"):
        cvm.carregar(tmp_path)


def test_comparativo_zerado_nao_apaga_o_lucro_publicado(empresas):
    assert empresas[ABC].lucro_anual[2024] == 971_274_000
    assert empresas[ABC].lucro_anual[2025] == 1_002_000_000
    assert all(v != 0 for e in empresas.values() for v in e.lucro_anual.values())


def test_consolidado_zerado_usa_o_balanco_individual(empresas):
    tim = empresas[TIM]
    assert tim.lucro_anual[2024] == 3_153_881_000
    assert tim.lucro_anual[2025] == 4_311_984_000
    assert tim.patrimonio and tim.patrimonio > 0


def test_virada_de_ano_mantem_quem_ainda_nao_entregou_o_balanco_novo(tmp_path, empresas):
    """Simula o início do ano: o pacote mais novo tem só uma empresa (registros reais, retirados os demais)."""
    pasta = tmp_path / "cvm"
    shutil.copytree(DADOS / "cvm", pasta)
    pacote = pasta / "dfp_cia_aberta_2025.zip"
    with zipfile.ZipFile(pacote) as z:
        membros = {n: z.read(n).splitlines(keepends=True) for n in z.namelist()}
    with zipfile.ZipFile(pacote, "w") as z:
        for nome, linhas in membros.items():
            z.writestr(nome, b"".join([linhas[0], *(l for l in linhas[1:] if l.startswith(WEG.encode()))]))

    (pasta / "itr_cia_aberta_2026.zip").unlink()  # em janeiro ainda não há trimestral do ano seguinte
    novas = {e.cnpj: e for e in cvm.carregar(pasta)}

    assert set(novas) == set(empresas)
    petrobras = novas[PETROBRAS]
    assert max(petrobras.lucro_anual) == 2024
    # anual 2024 completado pelo trimestral de 2025 (o de 2026 não serve)
    assert petrobras.data_balanco == "2025-09-30"
    assert petrobras.lucro_12m != petrobras.lucro_anual[2024]
    assert petrobras.acoes and petrobras.patrimonio
    assert max(novas[WEG].lucro_anual) == 2025


def test_depois_do_primeiro_trimestral_balanco_atrasado_sai_da_lista(tmp_path):
    """Havendo trimestral de 2026, o prazo do balanço de 2025 já passou."""
    pasta = tmp_path / "cvm"
    shutil.copytree(DADOS / "cvm", pasta)
    pacote = pasta / "dfp_cia_aberta_2025.zip"
    with zipfile.ZipFile(pacote) as z:
        membros = {n: z.read(n).splitlines(keepends=True) for n in z.namelist()}
    with zipfile.ZipFile(pacote, "w") as z:
        for nome, linhas in membros.items():
            z.writestr(nome, b"".join([linhas[0], *(l for l in linhas[1:] if l.startswith(WEG.encode()))]))

    assert [e.cnpj for e in cvm.carregar(pasta)] == [WEG]


def test_analise_atual_usa_so_os_balancos_recentes(monkeypatch):
    """O histórico longo, baixado para o teste histórico, não entra na nota de hoje."""
    monkeypatch.setattr(cvm, "PACOTES_ANUAIS", 2)
    petrobras = next(e for e in cvm.carregar(DADOS / "cvm") if e.cnpj == PETROBRAS)
    assert sorted(petrobras.lucro_anual) == [2023, 2024, 2025]
