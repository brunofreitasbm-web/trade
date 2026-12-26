"""Claude AI Trading Terminal — Etapa 1A.  Uso: streamlit run app.py"""
from __future__ import annotations

import datetime as dt

import streamlit as st

from terminal import atualizar, configuracao, servico
from terminal.historico import precos_b3
from terminal.interface import paineis

st.set_page_config(page_title="Claude AI Trading Terminal", page_icon="📈", layout="wide")


@st.cache_data(show_spinner="Lendo cotações da B3…")
def _cotacoes(pasta: str, assinatura: float):
    return precos_b3.carregar(servico.pathlib.Path(pasta))


def carregar_painel():
    pasta = servico.pasta_dados()
    arquivos = sorted((pasta / "b3").glob("COTAHIST_A*.ZIP"))
    cotacoes = _cotacoes(str(pasta / "b3"), sum(a.stat().st_mtime for a in arquivos[-2:])) if arquivos else {}
    return servico.montar(configuracao.carregar(), pasta, dt.date.today(), cotacoes)


AREAS = ["1. Setor", "2. Empresa", "3. Momento", "4. Ordem",
         "Posições", "Placar", "Indicadores", "Teste histórico", "Registro"]


def principal() -> None:
    with st.sidebar:
        area = st.radio("Passos", AREAS)
        st.divider()
        if st.button("Atualizar dados oficiais", help="CVM, B3, BCB, IBGE, ONS, ANP e MDIC. Leva alguns minutos."):
            with st.status("Atualizando…", expanded=True) as estado:
                falhas = atualizar.atualizar(servico.pasta_dados(), avisar=st.write)
                estado.update(label="Atualização concluída" if not falhas else "Concluída com falhas")
            for falha in falhas:
                st.error(falha)

    painel = carregar_painel()
    paineis.topo(painel)
    if painel.obtido_em is None:
        st.warning("Ainda não há dados. Use o botão “Atualizar dados oficiais” ao lado ou rode "
                   "`python -m terminal.atualizar`. Nenhum dado de exemplo é exibido.")
        return
    if area == "1. Setor":
        paineis.setores(painel)
    elif area == "2. Empresa":
        paineis.empresa(painel)
    elif area == "3. Momento":
        paineis.etapa_futura("Momento da compra", "2", "Velas, volume, tendência e regra de entrada.")
    elif area == "4. Ordem":
        paineis.etapa_futura("Ordem", "3", "Nenhum código de envio de ordem existe nesta versão.")
    elif area == "Posições":
        paineis.etapa_futura("Posições", "2", "Saldo e posições virão da sua conta, somente para leitura.")
    elif area == "Placar":
        paineis.etapa_futura("Placar", "2", "Primeiro em modo hipotético; com valores reais só na Etapa 3.")
    elif area == "Registro":
        paineis.etapa_futura("Registro", "2", "Cada decisão dos módulos ficará gravada com o motivo.")
    elif area == "Indicadores":
        paineis.indicadores(painel)
    else:
        paineis.etapa_futura("Teste histórico", "1B", "Comparação das estratégias com o Ibovespa.")


principal()
