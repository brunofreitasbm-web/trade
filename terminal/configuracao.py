"""Limites configuráveis. São parâmetros do aplicativo, não recomendações financeiras."""
from __future__ import annotations

import os
import pathlib
import tomllib

from pydantic import BaseModel, ConfigDict, Field

RAIZ = pathlib.Path(__file__).resolve().parent.parent


class _Secao(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Lynch(_Secao):
    anos_minimos: int = Field(3, ge=2)
    nota_minima: float = Field(60, ge=0, le=100)
    peg_maximo: float = Field(1.5, gt=0)
    divida_patrimonio_boa: float = Field(0.35, ge=0)
    divida_patrimonio_ruim: float = Field(1.5, gt=0)
    crescimento_rapido: float = 0.20
    crescimento_solido: float = 0.08
    pl_baixo_ciclica: float = 8.0
    folga_estoques: float = 0.10


class Ranking(_Secao):
    minimo_empresas: int = Field(3, ge=1)
    liquidez_minima_diaria: float = Field(1_000_000, ge=0)


class Indicadores(_Secao):
    tolerancia: float = Field(0.01, ge=0)
    minimo_validos: int = Field(3, ge=1)


class Estrategias(_Secao):
    """Fixados antes do primeiro teste histórico; mudar depois de ver o resultado o invalida."""
    corte: float = Field(0.30, gt=0, le=1)  # fração aprovada nas estratégias por ordenação
    votos_minimos: int = Field(4, ge=1, le=6)
    custo_por_lado: float = Field(0.002, ge=0, le=0.05)  # taxas e diferença de preço na execução
    vagas_minimas: int = Field(5, ge=1)  # no teste, cada ação recebe no máximo 1/5
    liquidez_alta: float = Field(20_000_000, ge=0)


class Configuracao(_Secao):
    lynch: Lynch = Lynch()
    ranking: Ranking = Ranking()
    indicadores: Indicadores = Indicadores()
    estrategias: Estrategias = Estrategias()


def carregar(caminho: pathlib.Path | None = None) -> Configuracao:
    """Lê configuracao.toml; sem o arquivo, usa os valores padrão."""
    caminho = caminho or pathlib.Path(os.environ.get("TERMINAL_CONFIG") or RAIZ / "configuracao.toml")
    if not caminho.exists():
        return Configuracao()
    with open(caminho, "rb") as arquivo:
        return Configuracao(**tomllib.load(arquivo))
