import plotly.graph_objects as go

LARANJA = "#ff8a1f"


def linha(serie, titulo: str, unidade: str) -> go.Figure:
    figura = go.Figure(go.Scatter(x=[d for d, _ in serie], y=[v for _, v in serie],
                                  mode="lines", line={"color": LARANJA, "width": 2}, name=titulo))
    figura.update_layout(title=titulo, yaxis_title=unidade, height=300, template="plotly_dark",
                         margin={"l": 10, "r": 10, "t": 40, "b": 10},
                         paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    return figura


def lucros(anual: dict[int, float]) -> go.Figure:
    anos = sorted(anual)
    valores = [anual[a] / 1e6 for a in anos]
    figura = go.Figure(go.Bar(x=[str(a) for a in anos], y=valores,
                              marker_color=[LARANJA if v > 0 else "#e5484d" for v in valores]))
    figura.update_layout(title="Lucro anual do controlador", yaxis_title="R$ milhões", height=300,
                         template="plotly_dark", margin={"l": 10, "r": 10, "t": 40, "b": 10},
                         paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    return figura


def comparacao(variantes: list[dict]) -> go.Figure:
    cores = [LARANJA, "#4cc2ff", "#8fd694", "#c792ea"]
    figura = go.Figure()
    for cor, v in zip(cores, variantes):
        figura.add_scatter(x=[d for d, _ in v["curva"]], y=[100 * x for _, x in v["curva"]], mode="lines",
                           name=v["nome"], line={"color": cor, "width": 2})
    figura.update_layout(title="R$ 100 aplicados no começo do teste", yaxis_title="R$", height=420,
                         template="plotly_dark", margin={"l": 10, "r": 10, "t": 40, "b": 10},
                         legend={"orientation": "h"}, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    return figura
