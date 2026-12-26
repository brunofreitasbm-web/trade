"""Ranking de setores. Lynch escolhia empresas: esta agregação é uma adaptação do aplicativo."""
from __future__ import annotations

import dataclasses
import statistics

from terminal.lynch.indicadores import APROVA, Analise


SEM_SETOR = "Sem setor definido"


@dataclasses.dataclass(frozen=True)
class Setor:
    nome: str
    mediana: float
    proporcao_aprovadas: float
    empresas: tuple[Analise, ...]


def nome_setor(original: str) -> str:
    """Junta as holdings ao setor em que investem e unifica as grafias da CVM."""
    nome = original.removeprefix("Emp. Adm. Part.").strip(" -")
    if nome.startswith(("Const", "Constru")):
        return "Construção Civil e Materiais"
    if nome.startswith(("Máqs", "Máquinas")):
        return "Máquinas, Equipamentos, Veículos e Peças"
    return nome or SEM_SETOR


def ranquear_setores(analises: list[Analise], minimo: int) -> list[Setor]:
    grupos: dict[str, list[Analise]] = {}
    for analise in analises:
        nome = nome_setor(analise.empresa.setor)
        if analise.nota is not None and nome not in (SEM_SETOR, "Sem Setor Principal"):
            grupos.setdefault(nome, []).append(analise)
    setores = [
        Setor(
            nome,
            statistics.median(a.nota for a in itens),
            sum(a.voto == APROVA for a in itens) / len(itens),
            tuple(sorted(itens, key=lambda a: a.nota, reverse=True)),
        )
        for nome, itens in grupos.items()
        if len(itens) >= minimo
    ]
    return sorted(setores, key=lambda s: (s.mediana, s.proporcao_aprovadas), reverse=True)
