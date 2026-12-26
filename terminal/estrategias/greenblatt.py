"""Fórmula Mágica (Joel Greenblatt): lucro operacional sobre preço e sobre capital empregado."""
from __future__ import annotations


def medidas(exercicio, valor_mercado: float | None, financeira: bool, setor: str) -> tuple[float, float] | None:
    """(rendimento, retorno sobre capital). None quando o método não se aplica ou falta conta."""
    e = exercicio
    if financeira or "energia elétrica" in setor.lower():
        return None
    contas = (valor_mercado, e.ebit, e.divida, e.caixa, e.ativo_circulante, e.passivo_circulante, e.imobilizado)
    if any(c is None for c in contas):
        return None
    valor_da_firma = valor_mercado + e.divida - e.caixa
    capital = e.ativo_circulante - e.passivo_circulante + e.imobilizado
    if valor_da_firma <= 0 or capital <= 0:
        return None
    return e.ebit / valor_da_firma, e.ebit / capital


def combinar(por_empresa: dict) -> dict:
    """Soma das posições nas duas medidas (menor é melhor). Quem não tem medida fica None."""
    validas = {k: v for k, v in por_empresa.items() if v is not None}
    posicoes = dict.fromkeys(validas, 0)
    for i in (0, 1):
        for posicao, chave in enumerate(sorted(validas, key=lambda k: validas[k][i], reverse=True)):
            posicoes[chave] += posicao
    return {k: posicoes.get(k) for k in por_empresa}
