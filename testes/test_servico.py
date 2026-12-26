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
