"""Arquivo oficial de cotações da B3. Usa linhas reais gravadas localmente (fora do Git)."""
import pytest

from conftest import GRAVACOES
from terminal.historico import precos_b3

AMOSTRA = GRAVACOES / "cotahist.txt"
requer_gravacao = pytest.mark.skipif(not AMOSTRA.exists(), reason="rode: python testes/baixar_gravacoes.py --b3")


@requer_gravacao
def test_ultimo_fechamento_e_data():
    linhas = AMOSTRA.read_text(encoding="latin-1").splitlines()
    cotacoes = precos_b3.ler(linhas)
    petr = cotacoes["PETR4"]
    ultima = max((l for l in linhas if l[12:24].strip() == "PETR4"), key=lambda l: l[2:10])
    assert petr.data == f"{ultima[2:6]}-{ultima[6:8]}-{ultima[8:10]}"
    assert petr.fechamento == pytest.approx(int(ultima[108:121]) / 100 / int(ultima[210:217]))


@requer_gravacao
def test_volume_medio_dos_ultimos_trinta_pregoes():
    linhas = [l for l in AMOSTRA.read_text(encoding="latin-1").splitlines() if l[12:24].strip() == "WEGE3"]
    volumes = [int(l[170:188]) / 100 for l in sorted(linhas, key=lambda l: l[2:10])[-30:]]
    assert precos_b3.ler(linhas)["WEGE3"].volume_medio == pytest.approx(sum(volumes) / len(volumes))


def test_cabecalho_e_linhas_de_outros_mercados_sao_ignorados():
    assert precos_b3.ler(["00COTAHIST.2026BOVESPA 20261223", "99COTAHIST.2026BOVESPA"]) == {}


def test_sem_arquivo_na_pasta_devolve_vazio(tmp_path):
    assert precos_b3.carregar(tmp_path) == {}


def test_voto_de_lynch_com_preco_real(empresas):
    if not AMOSTRA.exists():
        pytest.skip("sem gravação de preços")
    from conftest import WEG
    from terminal.configuracao import Configuracao
    from terminal.lynch import indicadores

    preco = precos_b3.ler(AMOSTRA.read_text(encoding="latin-1").splitlines())["WEGE3"].fechamento
    weg = empresas[WEG]
    a = indicadores.analisar(weg, preco, Configuracao().lynch)
    assert a.pl == pytest.approx(preco / (weg.lucro_12m / weg.acoes))
    assert a.peg == pytest.approx(a.pl / (a.crescimento * 100))
    assert a.voto in ("APROVA", "REPROVA") and a.parcial is False


@requer_gravacao
def test_inicio_de_ano_completa_a_liquidez_com_o_ano_anterior(tmp_path):
    """Os mesmos registros reais, repartidos em dois arquivos anuais."""
    import zipfile

    linhas = [l for l in AMOSTRA.read_text(encoding="latin-1").splitlines(keepends=True)]
    datas = sorted({l[2:10] for l in linhas})
    for ano, parte in (("2025", datas[:-3]), ("2026", datas[-3:])):
        with zipfile.ZipFile(tmp_path / f"COTAHIST_A{ano}.ZIP", "w") as z:
            z.writestr(f"COTAHIST_A{ano}.TXT", "".join(l for l in linhas if l[2:10] in parte).encode("latin-1"))
    juntas = precos_b3.carregar(tmp_path)
    assert juntas == precos_b3.ler(linhas)
