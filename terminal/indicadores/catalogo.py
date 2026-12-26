from __future__ import annotations

import dataclasses
import pathlib
import tomllib

ARQUIVO = pathlib.Path(__file__).with_name("catalogo.toml")


@dataclasses.dataclass(frozen=True)
class Indicador:
    id: str
    nome: str
    grupo: str
    tipo: str
    unidade: str
    fonte: str
    prazo_dias: int
    motivo: str
    setores: dict[str, int]
    codigo: int | None = None
    caminho: str | None = None
    comparacao: str = "recente"
    atraso_dias: int = 0  # da referência à divulgação; usado só no teste histórico


def carregar(arquivo: pathlib.Path = ARQUIVO) -> list[Indicador]:
    with open(arquivo, "rb") as f:
        return [Indicador(**item) for item in tomllib.load(f)["indicador"]]
