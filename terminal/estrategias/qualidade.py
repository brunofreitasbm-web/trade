"""Qualidade (Novy-Marx, adaptado): caixa livre sobre ativos; na falta, lucro operacional."""
from __future__ import annotations


def medida(exercicio, financeira: bool = False) -> float | None:
    if financeira or not exercicio.ativo:
        return None
    if exercicio.caixa_operacional is not None and exercicio.investimento is not None:
        return (exercicio.caixa_operacional - exercicio.investimento) / exercicio.ativo
    return exercicio.ebit / exercicio.ativo if exercicio.ebit is not None else None
