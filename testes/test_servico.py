"""Montagem do painel: preços, setores, vento e tela."""
import shutil

import pytest
from streamlit.testing.v1 import AppTest

from conftest import DADOS, ITAU, PETROBRAS, RAIZ
from terminal import servico
from terminal.historico.precos_b3 import Cotacao, ler
from terminal.indicadores import coleta


def test_anp_ignora_meses_futuros_zerados():
    texto = ("ANO;MÊS;GRANDE REGIÃO;UNIDADE DA FEDERAÇÃO;PRODUTO;LOCALIZAÇÃO;PRODUÇÃO\n"
             "1997;JAN;REGIÃO NORTE;AMAZONAS;PETRÓLEO;TERRA;122200\n"
             "2026;DEZ;REGIÃO SUL;PARANÁ;PETRÓLEO;MAR;0\n")  # linhas reais do arquivo
    serie = coleta.ler_anp(texto)
    assert [v for _, v in serie] == [122200]


def test_sem_cotacao_nao_ha_preco(empresas):
    assert servico.escolher_cotacao(empresas[PETROBRAS], {}) is None


def test_escolhe_o_codigo_mais_negociado_e_ignora_unit(empresas):
    from conftest import GRAVACOES

    amostra = GRAVACOES / "cotahist.txt"
    if not amostra.exists():
        pytest.skip("sem gravação de preços")
    cotacoes = ler(amostra.read_text(encoding="latin-1").splitlines())
    codigo, cotacao = servico.escolher_cotacao(empresas[ITAU], cotacoes)
    assert codigo == "ITUB4" and isinstance(cotacao, Cotacao)


def test_base_processada_vai_e_volta(empresas, tmp_path):
    servico.salvar_empresas(tmp_path, list(empresas.values()), "2026-12-26")
    obtido, lidas = servico.ler_empresas(tmp_path)
    assert obtido == "2026-12-26"
    assert {e.cnpj: e for e in lidas} == empresas


def montar_pasta(tmp_path, empresas):
    servico.salvar_empresas(tmp_path, list(empresas.values()), "2026-12-26")
    for ident, serie in (
        ("selic", coleta.ler_sgs(_json("sgs_432.json"), ate=__import__("datetime").date(2026, 12, 26))),
        ("desemprego", coleta.ler_ibge(_json("ibge_6381.json"))),
    ):
        coleta.salvar(tmp_path / "indicadores", ident, serie, "2026-12-26")


def _json(nome):
    import json

    return json.loads((DADOS / "indicadores" / nome).read_text(encoding="utf-8"))


def abrir(monkeypatch, pasta, config=None):
    monkeypatch.setenv("TERMINAL_DADOS", str(pasta))
    monkeypatch.setenv("TERMINAL_CONFIG", str(config or pasta / "nao_existe.toml"))
    return AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30).run()


def textos(app):
    elementos = [*app.markdown, *app.info, *app.warning, *app.caption, *app.title, *app.subheader, *app.error]
    return " ".join(str(e.value) for e in elementos)


def test_tela_sem_dados_explica_como_obter(monkeypatch, tmp_path):
    app = abrir(monkeypatch, tmp_path)
    assert not app.exception
    assert "python -m terminal.atualizar" in textos(app)


def test_tela_com_balancos_mostra_setores_e_avisa_que_nao_ha_ordens(monkeypatch, tmp_path, empresas):
    montar_pasta(tmp_path, empresas)
    config = tmp_path / "config.toml"
    config.write_text("[ranking]\nminimo_empresas = 1\n", encoding="utf-8")
    app = abrir(monkeypatch, tmp_path, config)
    assert not app.exception
    assert "sem ordens" in textos(app).lower()
    assert len(app.dataframe) >= 1


@pytest.mark.parametrize("passo", ["2. Empresa", "3. Momento", "4. Ordem", "Posições", "Placar", "Indicadores", "Teste histórico", "Registro"])
def test_cada_area_abre_sem_erro(monkeypatch, tmp_path, empresas, passo):
    montar_pasta(tmp_path, empresas)
    config = tmp_path / "config.toml"
    config.write_text("[ranking]\nminimo_empresas = 1\n", encoding="utf-8")
    app = abrir(monkeypatch, tmp_path, config)
    app.radio[0].set_value(passo).run()
    assert not app.exception


def test_comexstat_pede_o_ano_inteiro(monkeypatch):
    """A fonte aplica o intervalo de meses a cada ano: começar em dezembro traria só dezembros."""
    import datetime as dt
    from terminal import rede
    from terminal.indicadores import catalogo

    pedido = {}

    class Resposta:
        def json(self):
            return _json("comex_2601.json")

    monkeypatch.setattr(rede, "buscar", lambda url, corpo=None: pedido.update(corpo) or Resposta())
    item = next(i for i in catalogo.carregar() if i.tipo == "comexstat")
    coleta.baixar(item, dt.date(2026, 12, 26))
    assert pedido["period"] == {"from": "2024-01", "to": "2026-12"}


def test_situacao_de_cada_indicador(monkeypatch, tmp_path, empresas):
    montar_pasta(tmp_path, empresas)
    app = abrir(monkeypatch, tmp_path)
    app.radio[0].set_value("Indicadores").run()
    tabela = app.dataframe[0].value
    situacao = dict(zip(tabela["Indicador"], tabela["Situação"]))
    assert situacao["Dólar (venda)"] == "INDISPONÍVEL"  # nada foi baixado para ele


@pytest.mark.parametrize("dias, avisa", [(3, False), (9, True)])
def test_preco_antigo_gera_aviso(dias, avisa):
    import datetime as dt
    from terminal.interface.paineis import preco_antigo

    hoje = dt.date(2026, 12, 26)
    assert preco_antigo((hoje - dt.timedelta(days=dias)).isoformat(), hoje) is avisa


def preparar_com_votos(tmp_path):
    """Pasta de dados montada só com os recortes reais da CVM e as linhas gravadas da B3."""
    import zipfile
    from conftest import GRAVACOES
    from terminal.configuracao import Configuracao
    from terminal.lynch import cvm

    amostra = GRAVACOES / "cotahist.txt"
    if not amostra.exists():
        pytest.skip("rode: python testes/baixar_gravacoes.py --b3")
    shutil.copytree(DADOS / "cvm", tmp_path / "cvm")
    (tmp_path / "b3").mkdir()
    linhas = amostra.read_bytes().splitlines(keepends=True)
    for ano in (b"2025", b"2026"):
        with zipfile.ZipFile(tmp_path / "b3" / f"COTAHIST_A{ano.decode()}.ZIP", "w") as z:
            z.writestr("COTAHIST.TXT", b"".join(l for l in linhas if l[2:6] == ano))
    servico.salvar_empresas(tmp_path, cvm.carregar(tmp_path / "cvm"), "2026-12-26")
    servico.calcular_votos(tmp_path, Configuracao())
    return tmp_path


def test_votos_de_hoje_ficam_gravados_e_lynch_vem_da_analise_atual(tmp_path):
    from conftest import WEG
    from terminal.configuracao import Configuracao

    pasta = preparar_com_votos(tmp_path)
    cotacoes = servico.precos_b3.carregar(pasta / "b3")
    import datetime as dt
    painel = servico.montar(Configuracao(), pasta, dt.date(2026, 12, 26), cotacoes)
    linha = painel.linhas[WEG]
    assert len(linha.votos) == 6 and linha.votos["lynch"] == linha.analise.voto
    assert painel.data_votos == max(c.data for c in cotacoes.values())
    assert painel.mercado_em_alta in (True, False)


def test_sem_votos_calculados_o_painel_avisa(monkeypatch, tmp_path, empresas):
    montar_pasta(tmp_path, empresas)
    config = tmp_path / "config.toml"
    config.write_text("[ranking]\nminimo_empresas = 1\n", encoding="utf-8")
    app = abrir(monkeypatch, tmp_path, config)
    app.radio[0].set_value("2. Empresa").run()
    assert "votos ainda não foram calculados" in textos(app)
    app.radio[0].set_value("Teste histórico").run()
    assert "python -m terminal.testar" in textos(app)


def test_tela_do_teste_historico_mostra_o_indice_e_as_ressalvas(monkeypatch, tmp_path):
    from terminal.configuracao import Configuracao

    pasta = preparar_com_votos(tmp_path)
    cfg = Configuracao()
    servico.rodar_teste(pasta, cfg, inicio="2025-12-01")
    app = abrir(monkeypatch, pasta)
    app.radio[0].set_value("Teste histórico").run()
    assert not app.exception
    assert "BOVA11 (índice)" in set(app.dataframe[0].value["Variante"])
    assert "dividendos" in textos(app)


@pytest.mark.parametrize("em_alta, liquida, vento_setor, esperado", [
    (True, True, "NEUTRO", []),
    (False, True, "NEUTRO", ["mercado em queda (BOVA11 abaixo da média de 10 meses)"]),
    (None, True, "NEUTRO", ["sem dado da tendência do mercado"]),
    (True, False, "CONTRA", ["negociação baixa ou sem preço", "vento contra o setor"]),
])
def test_motivos_do_hold(em_alta, liquida, vento_setor, esperado):
    from terminal.interface.paineis import bloqueios

    a_favor = dict.fromkeys(("lynch", "greenblatt", "piotroski", "qualidade"), "APROVA")
    assert bloqueios(a_favor, 4, liquida, vento_setor, em_alta) == esperado
