"""Regra de voto. "SEM DADO" nunca conta como aprovação."""
from __future__ import annotations

APROVA, REPROVA, SEM_DADO = "APROVA", "REPROVA", "SEM DADO"
NOMES = {"lynch": "Lynch", "greenblatt": "Fórmula Mágica", "piotroski": "F-Score", "qualidade": "Qualidade",
         "momentum": "Momentum", "volatilidade": "Baixa volatilidade"}


def por_corte(medidas: dict, corte: float, maior_melhor: bool = True) -> dict:
    """Aprova a fração `corte` com melhor medida; sem medida, SEM DADO."""
    validas = sorted((k for k, v in medidas.items() if v is not None), key=medidas.get, reverse=maior_melhor)
    aprovados = set(validas[:int(len(validas) * corte)])
    return {k: SEM_DADO if v is None else APROVA if k in aprovados else REPROVA for k, v in medidas.items()}


def aprovado(votos: dict[str, str], minimo: int) -> bool:
    return votos.get("lynch") == APROVA and sum(v == APROVA for v in votos.values()) >= minimo
