"""Desdobramentos e grupamentos a partir do próprio arquivo da B3.

A B3 marca o primeiro pregão "ex" na especificação do papel (EB, EG...), mas não informa o
tamanho do evento. O fator só é aceito quando o salto do preço indica claramente uma
proporção inteira; caso contrário fica incerto e o período não é usado. Dividendos não são
ajustados.
"""
from __future__ import annotations

from typing import NamedTuple


class Pregao(NamedTuple):
    data: str
    fechamento: float
    especificacao: str
    volume: float = 0.0


def _muda_quantidade(especificacao: str) -> bool:
    return any(p.startswith("E") and set(p[1:]) & {"B", "G"} for p in especificacao.split()[1:])


def _fator(razao: float) -> float | None:
    """>1 desdobramento, <1 grupamento, 1 sem ajuste, None incerto."""
    if 0.8 < razao < 1.25:
        return 1.0
    inversa = razao < 1
    valor = 1 / razao if inversa else razao
    inteiro = round(valor)
    if inteiro < 2 or abs(valor / inteiro - 1) > 0.10:
        return None
    return 1 / inteiro if inversa else float(inteiro)


def eventos(pregoes: list[Pregao]) -> dict[str, float | None]:
    achados = {}
    for anterior, atual in zip(pregoes, pregoes[1:]):
        if not _muda_quantidade(atual.especificacao) or _muda_quantidade(anterior.especificacao):
            continue
        fator = _fator(anterior.fechamento / atual.fechamento)
        if fator != 1.0:
            achados[atual.data] = fator
    return achados


def ajustar(pregoes: list[Pregao], marcados: dict[str, float | None] | None = None) -> list[tuple[str, float]]:
    """Fechamentos na base de ações de hoje. Evento incerto não altera o preço."""
    marcados = eventos(pregoes) if marcados is None else marcados
    divisor = 1.0
    saida = []
    for pregao in reversed(pregoes):
        saida.append((pregao.data, pregao.fechamento / divisor))
        divisor *= marcados.get(pregao.data) or 1.0
    return saida[::-1]
