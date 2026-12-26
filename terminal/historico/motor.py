"""Votos numa data passada e simulação de carteiras, sem usar nada posterior à data.

Ordem decidida no fechamento de um pregão é executada no fechamento do seguinte.
"""
from __future__ import annotations

import bisect
import dataclasses
import datetime as dt
import statistics

from terminal.configuracao import Configuracao
from terminal.estrategias import baixa_volatilidade, greenblatt, momentum, piotroski, qualidade, tendencia, votos
from terminal.historico import ajustes
from terminal.lynch import indicadores
from terminal.lynch.cvm import Empresa

CLASSES_DE_ACAO = ("3", "4", "5", "6")
INDICE = "BOVA11"


class Mercado:
    def __init__(self, pregoes: dict[str, list[ajustes.Pregao]]):
        self.pregoes = pregoes
        self.eventos = {c: ajustes.eventos(s) for c, s in pregoes.items()}
        self.ajustadas = {c: ajustes.ajustar(s, self.eventos[c]) for c, s in pregoes.items()}
        self.incertos = {c: frozenset(d for d, f in e.items() if f is None) for c, e in self.eventos.items()}
        dias = pregoes.get(INDICE) or [p for s in pregoes.values() for p in s]
        self.calendario = sorted({p.data for p in dias})

    def recentes(self, codigo: str, data: str, quantos: int = 30) -> list[ajustes.Pregao]:
        serie = self.pregoes.get(codigo, [])
        fim = bisect.bisect_right(serie, data, key=lambda p: p.data)
        return serie[max(0, fim - quantos):fim]

    def fator_entre(self, codigo: str, depois_de: str, ate: str) -> float | None:
        """Desdobramentos acumulados no intervalo; None se algum for incerto."""
        fator = 1.0
        for data, valor in self.eventos.get(codigo, {}).items():
            if depois_de < data <= ate:
                if valor is None:
                    return None
                fator *= valor
        return fator


def exercicio_vigente(historico, data: str):
    """O último balanço anual já entregue na data, se não for velho demais."""
    ano, mes = int(data[:4]), int(data[5:7])
    minimo = ano - (2 if mes <= 4 else 1)  # o prazo de entrega termina em março
    entregues = [a for a, e in historico.exercicios.items() if e.recebido <= data and a >= minimo]
    return historico.exercicios[max(entregues)] if entregues else None


def datas_de_revisao(calendario: list[str]) -> list[str]:
    """Último pregão de abril, agosto e dezembro (só meses já encerrados)."""
    return [d for d, seguinte in zip(calendario, calendario[1:])
            if d[:7] != seguinte[:7] and d[5:7] in ("04", "08", "12")]


@dataclasses.dataclass(frozen=True)
class Voto:
    codigo: str
    volume_medio: float
    votos: dict[str, str]


def _negociado(historico, mercado: Mercado, data: str, liquidez: float):
    limite = (dt.date.fromisoformat(data) - dt.timedelta(days=10)).isoformat()
    melhor = None
    for codigo in historico.codigos:
        ultimos = mercado.recentes(codigo, data)
        if not codigo.endswith(CLASSES_DE_ACAO) or not ultimos or ultimos[-1].data < limite:
            continue
        volume = sum(p.volume for p in ultimos) / len(ultimos)
        if volume >= liquidez and (melhor is None or volume > melhor[1]):
            melhor = (codigo, volume, ultimos[-1].fechamento)
    return melhor


def _empresa(historico, exercicio, data: str, acoes: float | None) -> Empresa:
    conhecidos = {a: e for a, e in historico.exercicios.items() if e.recebido <= data and a <= exercicio.ano}
    anterior = conhecidos.get(exercicio.ano - 1)

    def variacao(campo):
        novo, velho = getattr(exercicio, campo), getattr(anterior, campo) if anterior else None
        return novo / velho - 1 if novo is not None and velho else None

    return Empresa(
        cnpj=historico.cnpj, nome=historico.nome, setor=historico.setor, codigos=historico.codigos,
        financeira=historico.financeira,
        lucro_anual={a: e.lucro for a, e in conhecidos.items() if e.lucro is not None},
        lucro_12m=exercicio.lucro, lpa_anual=None, acoes=acoes, patrimonio=exercicio.patrimonio,
        divida=exercicio.divida, estoques=exercicio.estoques, crescimento_estoques=variacao("estoques"),
        crescimento_receita=variacao("receita"), data_balanco=f"{exercicio.ano}-12-31")


def votar(base: dict, mercado: Mercado, data: str, cfg: Configuracao) -> dict[str, Voto]:
    """Os seis votos de cada empresa com ação líquida na data."""
    votos_de, medidas = {}, {"greenblatt": {}, "qualidade": {}, "momentum": {}, "volatilidade": {}}
    for cnpj, historico in base.items():
        exercicio = exercicio_vigente(historico, data)
        negociado = _negociado(historico, mercado, data, cfg.ranking.liquidez_minima_diaria)
        if exercicio is None or negociado is None:
            continue
        codigo, volume, preco = negociado
        fator = mercado.fator_entre(codigo, f"{exercicio.ano}-12-31", data)
        acoes = exercicio.acoes * fator if exercicio.acoes and fator else None

        lynch = indicadores.analisar(_empresa(historico, exercicio, data, acoes), preco, cfg.lynch).voto
        anterior = historico.exercicios.get(exercicio.ano - 1)
        entre = mercado.fator_entre(codigo, f"{exercicio.ano - 1}-12-31", f"{exercicio.ano}-12-31")
        votos_de[cnpj] = (codigo, volume, {
            "lynch": lynch,
            "piotroski": piotroski.votar(exercicio, anterior, entre) if entre else votos.SEM_DADO,
        })
        medidas["greenblatt"][cnpj] = greenblatt.medidas(
            exercicio, preco * acoes if acoes else None, historico.financeira, historico.setor)
        medidas["qualidade"][cnpj] = qualidade.medida(exercicio, historico.financeira)
        serie, incertos = mercado.ajustadas[codigo], mercado.incertos[codigo]
        medidas["momentum"][cnpj] = momentum.retorno(serie, data, incertos)
        medidas["volatilidade"][cnpj] = baixa_volatilidade.oscilacao(serie, data, incertos)

    corte = cfg.estrategias.corte
    por_nome = {
        "greenblatt": votos.por_corte(greenblatt.combinar(medidas["greenblatt"]), corte, maior_melhor=False),
        "qualidade": votos.por_corte(medidas["qualidade"], corte),
        "momentum": votos.por_corte(medidas["momentum"], corte),
        "volatilidade": votos.por_corte(medidas["volatilidade"], corte, maior_melhor=False),
    }
    return {
        cnpj: Voto(codigo, volume, parciais | {nome: tabela[cnpj] for nome, tabela in por_nome.items()})
        for cnpj, (codigo, volume, parciais) in votos_de.items()
    }


@dataclasses.dataclass
class Resultado:
    curva: list[tuple[str, float]]
    compras: int = 0
    vendas: int = 0
    posicoes_medias: float = 0.0


def simular(series: dict, carteiras: list, dias: list[str], sinal, freio, custo: float,
            vagas_minimas: int, incertos: dict | None = None, veto=None) -> Resultado:
    """`carteiras`: [(data da revisão, códigos)]. `freio` e `veto` impedem só compras novas."""
    def preco(codigo, data):
        serie = series[codigo]
        i = bisect.bisect_right(serie, data, key=lambda p: p[0])
        return serie[i - 1][1] if i else None

    resultado, valor, atual, ordem, soma = Resultado([]), 1.0, {}, None, 0
    revisoes = [d for d, _ in carteiras]
    for i, dia in enumerate(dias):
        rendimento = 0.0
        for codigo, peso in atual.items():
            # evento de quantidade incerto: o salto do preço não é ganho nem perda
            if dia not in (incertos or {}).get(codigo, ()):
                rendimento += peso * (preco(codigo, dia) / preco(codigo, dias[i - 1]) - 1)
        valor *= 1 + rendimento
        if ordem is not None:
            for codigo in atual.keys() - ordem.keys():
                valor *= 1 - custo * atual[codigo]
                resultado.vendas += 1
            for codigo in ordem.keys() - atual.keys():
                valor *= 1 - custo * ordem[codigo]
                resultado.compras += 1
            atual = ordem
        resultado.curva.append((dia, valor))
        soma += len(atual)

        vigente = bisect.bisect_right(revisoes, dia) - 1
        carteira = carteiras[vigente][1] if vigente >= 0 else []
        peso = 1 / max(len(carteira), vagas_minimas)
        liberado = freio(dia)
        ordem = {c: peso for c in carteira
                 if preco(c, dia) and (c in atual or liberado and not (veto and veto(c, dia))) and sinal(c, dia)}
    resultado.posicoes_medias = soma / len(dias) if dias else 0.0
    return resultado


def resumir(curva: list[tuple[str, float]]) -> dict[str, float]:
    valores = [v for _, v in curva]
    anos = (dt.date.fromisoformat(curva[-1][0]) - dt.date.fromisoformat(curva[0][0])).days / 365.25
    total = valores[-1] / valores[0] - 1
    pico, queda = valores[0], 0.0
    for v in valores:
        pico = max(pico, v)
        queda = min(queda, v / pico - 1)
    diarios = [b / a - 1 for a, b in zip(valores, valores[1:])]
    return {
        "retorno_total": total,
        "retorno_anual": (1 + total) ** (1 / anos) - 1 if anos > 0 else 0.0,
        "maior_queda": queda,
        "oscilacao_anual": statistics.stdev(diarios) * 252 ** 0.5 if len(diarios) > 1 else 0.0,
    }


def sinais(mercado: Mercado) -> dict:
    """As três formas de entrada comparadas no teste."""
    dias = mercado.calendario
    fins_de_mes = [d for d, seguinte in zip(dias, dias[1:]) if d[:7] != seguinte[:7]]
    memoria: dict = {}

    def mensal(codigo, data):
        i = bisect.bisect_right(fins_de_mes, data) - 1
        if i < 0:
            return False
        chave = (codigo, fins_de_mes[i])
        if chave not in memoria:
            memoria[chave] = tendencia.em_alta(mercado.ajustadas[codigo], fins_de_mes[i]) is True
        return memoria[chave]

    def medias(codigo, data):
        serie = mercado.ajustadas[codigo]
        fim = bisect.bisect_right(serie, data, key=lambda p: p[0])
        if fim < 21:
            return False
        curta = sum(p for _, p in serie[fim - 9:fim]) / 9
        longa = sum(p for _, p in serie[fim - 21:fim]) / 21
        return curta > longa

    return {"Sem sinal técnico": lambda c, d: True, "Tendência de 10 meses": mensal, "Cruzamento 9 x 21 dias": medias}
