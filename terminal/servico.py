"""Junta balanços, preços e indicadores já baixados. Não acessa a rede."""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import pathlib

from terminal.configuracao import RAIZ, Configuracao
from terminal.estrategias import tendencia, votos
from terminal.historico import fundamentos, motor, precos_b3, teste_historico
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


def _gravar(arquivo: pathlib.Path, conteudo: dict) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    provisorio = arquivo.with_suffix(".tmp")
    provisorio.write_text(json.dumps(conteudo, ensure_ascii=False), encoding="utf-8")
    provisorio.replace(arquivo)


def _ler_json(arquivo: pathlib.Path) -> dict | None:
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else None


def _base_e_mercado(pasta: pathlib.Path, desde_balanco: int, desde_preco: int, avisar):
    base = fundamentos.carregar(pasta / "cvm", avisar, desde_balanco)
    codigos = {c for h in base.values() for c in h.codigos} | {motor.INDICE}
    avisar("Lendo as cotações")
    return base, motor.Mercado(precos_b3.carregar_series(pasta / "b3", codigos, desde_preco))


def calcular_votos(pasta: pathlib.Path, cfg: Configuracao, avisar=lambda _: None) -> None:
    """Os seis votos na data da última cotação."""
    arquivos = sorted((pasta / "b3").glob("COTAHIST_A*.ZIP"))
    if not arquivos:
        return
    ultimo = int(arquivos[-1].stem[-4:])
    # seis exercícios e dois anos de cotações bastam para votar hoje
    base, mercado = _base_e_mercado(pasta, ultimo - 6, ultimo - 1, avisar)
    if not mercado.calendario:
        return
    data = mercado.calendario[-1]
    indice = mercado.ajustadas.get(motor.INDICE, [])
    _gravar(pasta / "votos.json", {
        "data": data, "mercado_em_alta": tendencia.em_alta(indice, data),
        "votos": {c: v.votos for c, v in motor.votar(base, mercado, data, cfg).items()},
    })


def rodar_teste(pasta: pathlib.Path, cfg: Configuracao, avisar=lambda _: None, inicio: str = "2019-04-01") -> None:
    base, mercado = _base_e_mercado(pasta, 0, 0, avisar)
    longas = [(i, coleta.ler_salvo(pasta / "indicadores_historico", i.id)[1]) for i in catalogo.carregar()]
    series = [par for par in longas if par[1]]
    resultado = teste_historico.executar(base, mercado, cfg, inicio, avisar, series or None)
    resultado["indicadores_no_veto"] = len(series)
    _gravar(pasta / "teste_historico.json", resultado)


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
    votos: dict[str, str] | None = None


@dataclasses.dataclass
class Painel:
    obtido_em: str | None
    linhas: dict[str, Linha]  # por CNPJ
    setores: list[ranking.Setor]
    ventos: dict[str, tuple[str, list[vento.Efeito]]]
    indicadores: list[tuple[catalogo.Indicador, str | None, coleta.Serie]]
    data_precos: str | None
    data_votos: str | None = None
    mercado_em_alta: bool | None = None
    teste: dict | None = None
    votos_minimos: int = 4


def montar(cfg: Configuracao, pasta: pathlib.Path, hoje: dt.date, cotacoes: dict) -> Painel:
    obtido_em, empresas = ler_empresas(pasta)
    linhas, analises = {}, []
    salvos = _ler_json(pasta / "votos.json") or {}
    for empresa in empresas:
        escolhida = escolher_cotacao(empresa, cotacoes)
        codigo, cotacao = escolhida or (None, None)
        analise = indicadores.analisar(empresa, cotacao.fechamento if cotacao else None, cfg.lynch)
        liquida = cotacao.volume_medio >= cfg.ranking.liquidez_minima_diaria if cotacao else None
        seis = None
        if salvos:  # o voto de Lynch usa a análise de doze meses; os demais, o cálculo gravado
            outros = salvos["votos"].get(empresa.cnpj, dict.fromkeys(votos.NOMES, votos.SEM_DADO))
            seis = outros | {"lynch": analise.voto}
        linhas[empresa.cnpj] = Linha(analise, codigo, cotacao, liquida, seis)
        analises.append(analise)

    series = [(i, *coleta.ler_salvo(pasta / "indicadores", i.id)) for i in catalogo.carregar()]
    setores = ranking.ranquear_setores(analises, cfg.ranking.minimo_empresas)
    ventos = {
        s.nome: vento.do_setor(s.nome, [(i, serie) for i, _, serie in series], hoje,
                               cfg.indicadores.tolerancia, cfg.indicadores.minimo_validos)
        for s in setores
    }
    datas = [c.data for c in cotacoes.values()]
    return Painel(obtido_em, linhas, setores, ventos, series, max(datas) if datas else None,
                  salvos.get("data"), salvos.get("mercado_em_alta"), _ler_json(pasta / "teste_historico.json"),
                  cfg.estrategias.votos_minimos)
