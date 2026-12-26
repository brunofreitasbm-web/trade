"""Cotações do arquivo oficial da B3 (COTAHIST), mercado à vista em lote padrão.

Leiaute: https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/mercado-a-vista/cotacoes-historicas/
O preço é o do fechamento, sem ajuste por proventos ou desdobramentos.
"""
from __future__ import annotations

import dataclasses
import io
import itertools
import pathlib
import zipfile
from collections.abc import Iterable, Iterator

PREGOES_LIQUIDEZ = 30


@dataclasses.dataclass(frozen=True)
class Cotacao:
    data: str
    fechamento: float
    volume_medio: float
    pregoes: int = 0


def ler(linhas: Iterable[str]) -> dict[str, Cotacao]:
    pregoes: dict[str, list] = {}  # o arquivo não vem em ordem de data
    for linha in linhas:
        # tipo 01, lote padrão (CODBDI 02) no mercado à vista (010)
        if linha[:2] != "01" or linha[10:12] != "02" or linha[24:27] != "010":
            continue
        fator = int(linha[210:217]) or 1
        data = f"{linha[2:6]}-{linha[6:8]}-{linha[8:10]}"
        pregoes.setdefault(linha[12:24].strip(), []).append((data, int(linha[108:121]) / 100 / fator, int(linha[170:188]) / 100))
    resultado = {}
    for codigo, todos in pregoes.items():
        dias = sorted(todos)[-PREGOES_LIQUIDEZ:]
        resultado[codigo] = Cotacao(dias[-1][0], dias[-1][1], sum(d[2] for d in dias) / len(dias), len(dias))
    return resultado


def _linhas(arquivo: pathlib.Path) -> Iterator[str]:
    with zipfile.ZipFile(arquivo) as z, z.open(z.namelist()[0]) as bruto:
        yield from io.TextIOWrapper(bruto, encoding="latin-1")


def carregar(pasta: pathlib.Path) -> dict[str, Cotacao]:
    """Lê o arquivo anual mais recente; no início do ano, completa com o anterior."""
    arquivos = sorted(pathlib.Path(pasta).glob("COTAHIST_A*.ZIP"))[-2:]
    if not arquivos:
        return {}
    cotacoes = ler(_linhas(arquivos[-1]))
    if len(arquivos) == 2 and max((c.pregoes for c in cotacoes.values()), default=0) < PREGOES_LIQUIDEZ:
        cotacoes = ler(itertools.chain(_linhas(arquivos[0]), _linhas(arquivos[1])))
    return cotacoes
