"""Baixa volatilidade (Pim van Vliet): menor oscilação diária em doze meses."""
from __future__ import annotations

import statistics

from terminal.estrategias.momentum import janela


def oscilacao(serie, data: str, incertos=frozenset()) -> float | None:
    trecho = janela(serie, data, incertos)
    if not trecho:
        return None
    return statistics.stdev(b[1] / a[1] - 1 for a, b in zip(trecho, trecho[1:]))
