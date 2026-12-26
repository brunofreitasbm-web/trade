"""Tendência de dez meses (Mebane Faber)."""
from __future__ import annotations

import bisect

MESES = 10


def em_alta(serie, data: str) -> bool | None:
    """Último fechamento acima da média dos dez últimos fechamentos mensais."""
    fim = bisect.bisect_right(serie, data, key=lambda p: p[0])
    mensais: dict[str, float] = {}
    for dia, preco in serie[max(0, fim - 300):fim]:
        mensais[dia[:7]] = preco
    if len(mensais) < MESES:
        return None
    ultimos = [mensais[m] for m in sorted(mensais)[-MESES:]]
    return ultimos[-1] > sum(ultimos) / MESES
