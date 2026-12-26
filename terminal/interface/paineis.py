"""Telas da Etapa 1A. Só exibem o que o serviço calculou."""
from __future__ import annotations

import datetime as dt

import streamlit as st

from terminal.indicadores import vento
from terminal.interface import graficos
from terminal.lynch.ranking import nome_setor
from terminal.servico import Painel


def numero(valor: float | None, formato: str = "{:,.2f}") -> str:
    if valor is None:
        return "—"
    return formato.format(valor).replace(",", "§").replace(".", ",").replace("§", ".")


def data_br(texto) -> str:
    if not texto:
        return "—"
    return dt.date.fromisoformat(str(texto)).strftime("%d/%m/%Y")


def preco_antigo(data: str | None, hoje: dt.date, limite_dias: int = 5) -> bool:
    """Cinco dias corridos cobrem fim de semana com feriado."""
    return data is not None and (hoje - dt.date.fromisoformat(data)).days > limite_dias


def situacao(indicador, serie, hoje: dt.date) -> str:
    if not serie:
        return "INDISPONÍVEL"
    return "DESATUALIZADO" if vento.vencido(serie, indicador.prazo_dias, hoje) else "OK"


def topo(painel: Painel) -> None:
    st.title("Claude AI Trading Terminal")
    st.info("ETAPA 1A — somente análise: sem conexão com a corretora e sem ordens.")
    colunas = st.columns(4)
    colunas[0].metric("Resultado do dia", "R$ —", help="Disponível quando houver operações (Etapa 3).")
    colunas[1].metric("Resultado total", "R$ —", help="Disponível quando houver operações (Etapa 3).")
    colunas[2].metric("Balanços baixados em", data_br(painel.obtido_em))
    colunas[3].metric("Preços da B3 até", data_br(painel.data_precos))
    if preco_antigo(painel.data_precos, dt.date.today()):
        st.warning("Preços desatualizados: use “Atualizar dados oficiais”. P/L e PEG usam o preço antigo.")


def setores(painel: Painel) -> None:
    st.subheader("Setores, do mais ao menos favorável")
    st.caption("Nota: critérios de Peter Lynch aplicados a cada empresa. O ranking por setor é uma adaptação "
               "deste aplicativo (Lynch escolhia empresas). Holdings sem setor principal ficam fora. "
               "Não é recomendação de investimento.")
    if painel.data_precos is None:
        st.warning("Sem preços da B3: as notas são parciais (sem P/L e PEG) e nenhuma empresa é aprovada.")
    if not painel.setores:
        st.warning("Nenhum setor tem o número mínimo de empresas com nota.")
        return
    st.dataframe(
        [{"Setor": s.nome, "Nota mediana": round(s.mediana), "Aprovadas": f"{s.proporcao_aprovadas:.0%}",
          "Empresas": len(s.empresas), "Vento": painel.ventos[s.nome][0]} for s in painel.setores],
        hide_index=True, width="stretch",
    )
    nome = st.selectbox("Ver indicadores do setor", [s.nome for s in painel.setores], key="setor")
    situacao, efeitos = painel.ventos[nome]
    st.markdown(f"**Vento: {situacao}** — indicadores são hipóteses, ainda não testadas.")
    if situacao == "CONTRA":
        st.warning("Este setor ficaria bloqueado para compras novas (veto do setor).")
    if not efeitos:
        st.caption("Nenhum indicador cadastrado para este setor.")
        return
    st.dataframe(
        [{"Indicador": e.indicador.nome, "Efeito": e.situacao, "Valor": numero(e.valor), "Unidade": e.indicador.unidade,
          "Referência": e.data.strftime("%d/%m/%Y") if e.data else "—", "Por quê (hipótese)": e.indicador.motivo,
          "Fonte": e.indicador.fonte} for e in efeitos],
        hide_index=True, width="stretch",
    )


def empresa(painel: Painel) -> None:
    st.subheader("Empresa e cálculo")
    if not painel.setores:
        st.warning("Nenhum setor com empresas suficientes.")
        return
    nomes = [s.nome for s in painel.setores]
    anterior = st.session_state.get("setor")
    nome = st.selectbox("Setor", nomes, index=nomes.index(anterior) if anterior in nomes else 0)
    escolhido = next(s for s in painel.setores if s.nome == nome)
    linhas = [painel.linhas[a.empresa.cnpj] for a in escolhido.empresas]
    st.dataframe(
        [{"Empresa": l.analise.empresa.nome, "Código": l.codigo or ", ".join(l.analise.empresa.codigos),
          "Nota": round(l.analise.nota), "Parcial": "sim" if l.analise.parcial else "não",
          "Voto Lynch": l.analise.voto, "Categoria": l.analise.categoria,
          "Liquidez": "—" if l.liquida is None else ("suficiente" if l.liquida else "baixa")} for l in linhas],
        hide_index=True, width="stretch",
    )
    posicao = st.selectbox("Ver cálculo de", range(len(linhas)),
                           format_func=lambda i: linhas[i].analise.empresa.nome)
    linha = linhas[posicao]
    a, e = linha.analise, linha.analise.empresa
    st.markdown(f"### {e.nome}")
    st.caption(f"{nome_setor(e.setor)} · balanço de {data_br(e.data_balanco)} · fonte: CVM (DFP, ITR, FRE)")
    colunas = st.columns(4)
    colunas[0].metric("Voto Lynch", a.voto)
    colunas[1].metric("P/L", numero(a.pl, "{:,.1f}"))
    colunas[2].metric("PEG", numero(a.peg))
    colunas[3].metric("Dívida ÷ patrimônio", numero(a.divida_patrimonio))
    if linha.cotacao:
        st.caption(f"Preço: R$ {numero(linha.cotacao.fechamento)} ({linha.codigo}, fechamento de "
                   f"{data_br(linha.cotacao.data)}, B3, sem ajuste). Volume médio diário: "
                   f"R$ {numero(linha.cotacao.volume_medio, '{:,.0f}')}.")
    else:
        st.caption("Sem preço oficial para esta empresa: não há P/L nem PEG.")
    for alerta in a.alertas:
        st.warning(alerta)
    if a.criterios:
        st.dataframe([{"Critério": c.nome, "Pontos": f"{c.pontos:.0f} de {c.maximo:.0f}", "Conta": c.explicacao}
                      for c in a.criterios], hide_index=True, width="stretch")
    st.plotly_chart(graficos.lucros(e.lucro_anual))
    st.caption("Os outros cinco votos (Fórmula Mágica, F-Score, Qualidade, Momentum, Baixa volatilidade) "
               "chegam na Etapa 1B.")


def indicadores(painel: Painel) -> None:
    st.subheader("Indicadores externos")
    disponiveis = [(i, quando, serie) for i, quando, serie in painel.indicadores if serie]
    st.dataframe(
        [{"Grupo": i.grupo, "Indicador": i.nome, "Situação": situacao(i, serie, dt.date.today()), "Último valor": numero(serie[-1][1]) if serie else "INDISPONÍVEL",
          "Unidade": i.unidade, "Referência": serie[-1][0].strftime("%d/%m/%Y") if serie else "—",
          "Baixado em": data_br(quando), "Fonte": i.fonte} for i, quando, serie in painel.indicadores],
        hide_index=True, width="stretch",
    )
    if disponiveis:
        posicao = st.selectbox("Histórico de", range(len(disponiveis)),
                               format_func=lambda n: disponiveis[n][0].nome)
        indicador, _, serie = disponiveis[posicao]
        st.plotly_chart(graficos.linha(serie, indicador.nome, indicador.unidade))
    st.caption("Ainda sem coleta nesta versão: IF.data, ANEEL, ANS, ANAC, safra do IBGE e financiamento "
               "imobiliário. Sem fonte utilizável: Anatel, SUSEP e incentivos fiscais por empresa — veja o "
               "[painel da Receita](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/paineis/"
               "dashboards-das-atividades-de-beneficios-fiscais).")


def etapa_futura(titulo: str, etapa: str, descricao: str) -> None:
    st.subheader(titulo)
    st.info(f"Disponível na Etapa {etapa}. {descricao}")
