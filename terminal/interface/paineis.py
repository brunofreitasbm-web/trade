"""Telas da Etapa 1B. Só exibem o que o serviço calculou."""
from __future__ import annotations

import datetime as dt

import streamlit as st

from terminal.estrategias import votos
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
    st.info("ETAPA 1B — somente análise: sem conexão com a corretora e sem ordens.")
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
          "Voto Lynch": l.analise.voto,
          "Votos a favor": "—" if l.votos is None else f"{sum(v == votos.APROVA for v in l.votos.values())} de 6",
          "Categoria": l.analise.categoria,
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
    _votos(painel, linha)
    st.plotly_chart(graficos.lucros(e.lucro_anual))


def bloqueios(seis: dict, minimo: int, liquida: bool | None, vento_setor: str, em_alta: bool | None) -> list[str]:
    """Os motivos para não comprar; lista vazia quando os filtros de empresa passam."""
    motivos = []
    if not votos.aprovado(seis, minimo):
        motivos.append(f"precisa de Lynch e de {minimo} votos a favor")
    if not liquida:
        motivos.append("negociação baixa ou sem preço")
    if vento_setor == vento.CONTRA:
        motivos.append("vento contra o setor")
    if em_alta is False:
        motivos.append("mercado em queda (BOVA11 abaixo da média de 10 meses)")
    elif em_alta is None:
        motivos.append("sem dado da tendência do mercado")
    return motivos


def _votos(painel: Painel, linha) -> None:
    st.markdown("#### Os seis votos")
    if linha.votos is None:
        st.info("Os votos ainda não foram calculados: use “Atualizar dados oficiais”.")
        return
    st.dataframe([{"Estratégia": nome, "Voto": linha.votos[chave]} for chave, nome in votos.NOMES.items()],
                 hide_index=True, width="stretch")
    vento_setor = painel.ventos.get(nome_setor(linha.analise.empresa.setor), ("",))[0]
    motivos = bloqueios(linha.votos, painel.votos_minimos, linha.liquida, vento_setor, painel.mercado_em_alta)
    if motivos:
        st.warning("HOLD (não comprar): " + "; ".join(motivos) + ".")
    else:
        st.success("Passa pelos filtros de empresa. A decisão do momento de compra ainda não existe (Etapa 2).")
    tendencia = {True: "em alta", False: "em queda", None: "sem dado"}[painel.mercado_em_alta]
    st.caption(f"Votos calculados com cotações até {data_br(painel.data_votos)}. Mercado (BOVA11, 10 meses): "
               f"{tendencia}. Fórmula Mágica não se aplica a financeiras e elétricas; F-Score e Qualidade, "
               "a financeiras. SEM DADO não conta como aprovação.")


def _pct(valor: float) -> str:
    return numero(100 * valor, "{:,.1f}") + "%"


def teste_historico(painel: Painel) -> None:
    st.subheader("Teste histórico")
    r = painel.teste
    if r is None:
        st.info("O teste ainda não foi rodado. No terminal: `python -m terminal.testar` (baixa os arquivos "
                "desde 2015 e leva alguns minutos).")
        return
    st.caption(f"De {data_br(r['de'])} a {data_br(r['ate'])}. Revisões em abril, agosto e dezembro. "
               f"Custo de {_pct(r['parametros']['custo_por_lado'])} por compra ou venda.")
    principal = next(v for v in r["variantes"] if v["nome"] == "Sem sinal técnico")
    indice = next(v for v in r["variantes"] if v["nome"] == "BOVA11 (índice)")
    for periodo, medidas in principal["periodos"].items():
        base = indice["periodos"][periodo]
        lado = "acima" if medidas["retorno_anual"] > base["retorno_anual"] else "abaixo"
        st.markdown(f"**{periodo}:** regra completa {_pct(medidas['retorno_anual'])} ao ano, BOVA11 "
                    f"{_pct(base['retorno_anual'])} — **{lado} do índice**.")
    st.warning("Resultado passado não garante nada. São poucas ações e poucos anos; uma diferença pequena pode "
               "ser acaso. O teste não soma dividendos às ações (o BOVA11 os inclui), não usa o sinal de 60 "
               "minutos nem simula o seu capital de R$ 200.")
    linhas = []
    for v in r["variantes"]:
        linha = {"Grupo": v["grupo"], "Variante": v["nome"]}
        for periodo, m in v["periodos"].items():
            linha[f"{periodo}: ao ano"] = _pct(m["retorno_anual"])
            linha[f"{periodo}: maior queda"] = _pct(m["maior_queda"])
        linha["Compras"] = v["compras"]
        linha["Ações em média"] = v["posicoes_medias"]
        linhas.append(linha)
    st.dataframe(linhas, hide_index=True, width="stretch")
    escolhidas = st.multiselect("Comparar no gráfico", [v["nome"] for v in r["variantes"]],
                                default=[principal["nome"], indice["nome"]], max_selections=4)
    st.plotly_chart(graficos.comparacao([v for v in r["variantes"] if v["nome"] in escolhidas]))
    with st.expander("Ações aprovadas em cada revisão"):
        st.dataframe([{"Data": data_br(x["data"]), "Avaliadas": x["avaliadas"], "Aprovadas": len(x["aprovadas"]),
                       "Códigos": ", ".join(x["aprovadas"])} for x in r["revisoes"]], hide_index=True,
                     width="stretch")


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
