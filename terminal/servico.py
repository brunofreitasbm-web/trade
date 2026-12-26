"""Junta balanços, preços e indicadores já baixados. Não acessa a rede."""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import pathlib

from terminal.configuracao import RAIZ, Configuracao
from terminal.historico import precos_b3
from terminal.indicadores import catalogo, coleta, vento
from terminal.lynch import indicadores, ranking
from terminal.lynch.cvm import Empresa

CLASSES_DE_ACAO = ("3", "4", "5", "6")  # units (11) exigem a composição; ficam sem preço


def pasta_dados() -> pathlib.Path:
    return pathlib.Path(os.environ.get("TERMINAL_DADOS") or RAIZ / "dados")


def salvar_empresas(pasta: pathlib.Path, empresas: list[Empresa], obtido_em: str) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    conteudo = {"obtido_em": obtido_em, "empresas": [dataclasses.asdict(e) for e in empresas]}
    provisorio = pasta / "empresas.json.tmp"
    provisorio.write_text(json.dumps(conteudo, ensure_ascii=False), encoding="utf-8")
    provisorio.replace(pasta / "empresas.json")


def ler_empresas(pasta: pathlib.Path) -> tuple[str | None, list[Empresa]]:
    arquivo = pasta / "empresas.json"
    if not arquivo.exists():
        return None, []
    conteudo = json.loads(arquivo.read_text(encoding="utf-8"))
    empresas = [
        Empresa(**{**e, "codigos": tuple(e["codigos"]),
                   "lucro_anual": {int(a): v for a, v in e["lucro_anual"].items()}})
        for e in conteudo["empresas"]
    ]
    return conteudo["obtido_em"], empresas


def escolher_cotacao(empresa: Empresa, cotacoes: dict) -> tuple[str, precos_b3.Cotacao] | None:
    """O código de ação mais negociado da empresa."""
    candidatas = [(c, cotacoes[c]) for c in empresa.codigos if c.endswith(CLASSES_DE_ACAO) and c in cotacoes]
    return max(candidatas, key=lambda par: par[1].volume_medio) if candidatas else None


@dataclasses.dataclass
class Linha:
    analise: indicadores.Analise
    codigo: str | None
    cotacao: precos_b3.Cotacao | None
    liquida: bool | None


@dataclasses.dataclass
class Painel:
    obtido_em: str | None
    linhas: dict[str, Linha]  # por CNPJ
    setores: list[ranking.Setor]
    ventos: dict[str, tuple[str, list[vento.Efeito]]]
    indicadores: list[tuple[catalogo.Indicador, str | None, coleta.Serie]]
    data_precos: str | None


def montar(cfg: Configuracao, pasta: pathlib.Path, hoje: dt.date, cotacoes: dict) -> Painel:
    obtido_em, empresas = ler_empresas(pasta)
    linhas, analises = {}, []
    for empresa in empresas:
        escolhida = escolher_cotacao(empresa, cotacoes)
        codigo, cotacao = escolhida or (None, None)
        analise = indicadores.analisar(empresa, cotacao.fechamento if cotacao else None, cfg.lynch)
        liquida = cotacao.volume_medio >= cfg.ranking.liquidez_minima_diaria if cotacao else None
        linhas[empresa.cnpj] = Linha(analise, codigo, cotacao, liquida)
        analises.append(analise)

    series = [(i, *coleta.ler_salvo(pasta / "indicadores", i.id)) for i in catalogo.carregar()]
    setores = ranking.ranquear_setores(analises, cfg.ranking.minimo_empresas)
    ventos = {
        s.nome: vento.do_setor(s.nome, [(i, serie) for i, _, serie in series], hoje,
                               cfg.indicadores.tolerancia, cfg.indicadores.minimo_validos)
        for s in setores
    }
    datas = [c.data for c in cotacoes.values()]
    return Painel(obtido_em, linhas, setores, ventos, series, max(datas) if datas else None)
