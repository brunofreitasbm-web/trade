"""Momentum (Jegadeesh e Titman): retorno de doze meses."""
from __future__ import annotations

import bisect

PREGOES = 252


def janela(serie, data: str, incertos=frozenset()):
    """Os últimos doze meses até `data`; None se faltar histórico ou houver evento incerto."""
    fim = bisect.bisect_right(serie, data, key=lambda p: p[0])
    if fim <= PREGOES:
        return None
    trecho = serie[fim - PREGOES - 1:fim]
    if any(trecho[0][0] < d <= trecho[-1][0] for d in incertos):
        return None
    return trecho


def retorno(serie, data: str, incertos=frozenset()) -> float | None:
    trecho = janela(serie, data, incertos)
    return trecho[-1][1] / trecho[0][1] - 1 if trecho else None
