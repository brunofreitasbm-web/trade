"""F-Score de Joseph Piotroski (2000): nove sinais de saúde financeira."""
from __future__ import annotations

from terminal.estrategias.votos import APROVA, REPROVA, SEM_DADO

MINIMO = 7


def _razao(a, b):
    return a / b if a is not None and b else None


def sinais(atual, anterior, fator: float = 1.0) -> dict[str, bool | None]:
    """`fator` é o desdobramento ocorrido entre os dois balanços."""
    def comparar(x, y, maior=True):
        if x is None or y is None:
            return None
        return x > y if maior else x <= y

    lucro, caixa = atual.lucro, atual.caixa_operacional
    return {
        "lucro positivo": None if lucro is None else lucro > 0,
        "caixa operacional positivo": None if caixa is None else caixa > 0,
        "retorno sobre ativo maior": comparar(_razao(lucro, atual.ativo), _razao(anterior.lucro, anterior.ativo)),
        "caixa maior que o lucro": comparar(caixa, lucro),
        "dívida longa não aumentou": comparar(_razao(atual.divida_longa, atual.ativo),
                                              _razao(anterior.divida_longa, anterior.ativo), maior=False),
        "liquidez corrente maior": comparar(_razao(atual.ativo_circulante, atual.passivo_circulante),
                                            _razao(anterior.ativo_circulante, anterior.passivo_circulante)),
        "sem emissão de ações": comparar(atual.acoes, anterior.acoes * fator * 1.02 if anterior.acoes else None,
                                         maior=False),
        "margem bruta maior": comparar(_razao(atual.lucro_bruto, atual.receita),
                                       _razao(anterior.lucro_bruto, anterior.receita)),
        "giro do ativo maior": comparar(_razao(atual.receita, atual.ativo), _razao(anterior.receita, anterior.ativo)),
    }


def pontuar(atual, anterior, fator: float = 1.0) -> tuple[int, int]:
    valores = [v for v in sinais(atual, anterior, fator).values() if v is not None]
    return sum(valores), len(valores)


def votar(atual, anterior, fator: float = 1.0) -> str:
    if atual is None or anterior is None:
        return SEM_DADO
    pontos, avaliados = pontuar(atual, anterior, fator)
    if pontos >= MINIMO:
        return APROVA
    return REPROVA if pontos + (9 - avaliados) < MINIMO else SEM_DADO
