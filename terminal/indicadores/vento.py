"""Vento a favor ou contra um setor, a partir da tendência dos seus indicadores."""
from __future__ import annotations

import bisect
import dataclasses
import datetime as dt

from terminal.indicadores.catalogo import Indicador
from terminal.indicadores.coleta import Serie

A_FAVOR, CONTRA, NEUTRO, SEM_DADO = "A FAVOR", "CONTRA", "NEUTRO", "SEM DADO SUFICIENTE"


def _referencia(serie: Serie, comparacao: str) -> float | None:
    ultima = serie[-1][0]
    if comparacao == "ano":
        # mesmo período do ano anterior (evita confundir estação do ano com tendência)
        alvo = ultima - dt.timedelta(days=365)
        perto = [(abs((d - alvo).days), v) for d, v in serie if abs((d - alvo).days) <= 20]
        return min(perto)[1] if perto else None
    janela = [v for d, v in serie if 30 <= (ultima - d).days <= 120]
    if len(janela) > 3:  # séries diárias ou semanais: média da janela
        return sum(janela) / len(janela)
    anteriores = [v for _, v in serie[-4:-1]]
    return sum(anteriores) / len(anteriores) if anteriores else None


def tendencia(serie: Serie, comparacao: str, em_pontos: bool, tolerancia: float) -> int | None:
    """1 subiu, -1 caiu, 0 estável, None sem base de comparação.

    Em séries percentuais a folga é de 0,1 ponto; nas demais, relativa (`tolerancia`).
    """
    if not serie:
        return None
    referencia = _referencia(serie, comparacao)
    if referencia is None:
        return None
    diferenca = serie[-1][1] - referencia
    folga = 0.1 if em_pontos else abs(referencia) * tolerancia
    if abs(diferenca) < folga:
        return 0
    return 1 if diferenca > 0 else -1


def vencido(serie: Serie, prazo_dias: int, hoje: dt.date) -> bool:
    return not serie or (hoje - serie[-1][0]).days > prazo_dias


def conhecida_em(serie: Serie, data: dt.date, atraso_dias: int) -> Serie:
    """O trecho da série que já tinha sido divulgado na data."""
    return serie[:bisect.bisect_right(serie, data - dt.timedelta(days=atraso_dias), key=lambda p: p[0])]


def combinar(votos: list[int | None], minimo: int) -> str:
    validos = [v for v in votos if v is not None]
    if len(validos) < minimo:
        return SEM_DADO
    if sum(v < 0 for v in validos) > len(validos) / 2:
        return CONTRA
    if sum(v > 0 for v in validos) > len(validos) / 2:
        return A_FAVOR
    return NEUTRO


@dataclasses.dataclass(frozen=True)
class Efeito:
    indicador: Indicador
    valor: float | None
    data: dt.date | None
    voto: int | None  # 1 a favor, -1 contra, 0 neutro, None fora da conta
    situacao: str


def avaliar(indicador: Indicador, serie: Serie, direcao: int, hoje: dt.date, tolerancia: float) -> Efeito:
    if not serie:
        return Efeito(indicador, None, None, None, "INDISPONÍVEL")
    data, valor = serie[-1]
    if vencido(serie, indicador.prazo_dias, hoje):
        return Efeito(indicador, valor, data, None, "DESATUALIZADO")
    sinal = tendencia(serie, indicador.comparacao, indicador.unidade.startswith("%"), tolerancia)
    if sinal is None:
        return Efeito(indicador, valor, data, None, "SEM COMPARAÇÃO")
    voto = sinal * direcao
    return Efeito(indicador, valor, data, voto, {1: "A FAVOR", -1: "CONTRA", 0: "NEUTRO"}[voto])


def do_setor(setor: str, itens: list[tuple[Indicador, Serie]], hoje: dt.date,
             tolerancia: float, minimo: int) -> tuple[str, list[Efeito]]:
    nome = setor.lower()
    efeitos = []
    for indicador, serie in itens:
        direcao = next((d for trecho, d in indicador.setores.items() if trecho in nome), None)
        if direcao is not None:
            efeitos.append(avaliar(indicador, serie, direcao, hoje, tolerancia))
    return combinar([e.voto for e in efeitos], minimo), efeitos
