"""Critérios de Peter Lynch (One Up on Wall Street) traduzidos em regras explícitas.

Os limites e pesos são escolhas deste aplicativo, configuráveis, e não recomendação.
"""
from __future__ import annotations

import dataclasses

from terminal.configuracao import Lynch
from terminal.lynch.cvm import Empresa

APROVA, REPROVA, SEM_DADO = "APROVA", "REPROVA", "SEM DADO"
INSUFICIENTE = "DADO INSUFICIENTE"
CICLICOS = ("metalurgia", "siderurgia", "extração mineral", "papel", "constru", "petróleo",
            "máqs", "veíc", "transporte", "químic", "agricultura", "têxtil")


@dataclasses.dataclass(frozen=True)
class Criterio:
    nome: str
    pontos: float
    maximo: float
    explicacao: str


@dataclasses.dataclass(frozen=True)
class Analise:
    empresa: Empresa
    preco: float | None
    pl: float | None
    crescimento: float | None
    peg: float | None
    divida_patrimonio: float | None
    categoria: str
    nota: float | None
    parcial: bool
    voto: str
    criterios: tuple[Criterio, ...]
    alertas: tuple[str, ...]


def _proporcional(valor: float, zero: float, cheio: float) -> float:
    """0 em `zero`, 1 em `cheio`, linear entre os dois."""
    return min(1.0, max(0.0, (valor - zero) / (cheio - zero)))


def _crescimento(lucros: dict[int, float], minimo: int) -> float | None:
    anos = sorted(lucros)[-6:]
    if len(anos) < minimo:
        return None
    inicio, fim = lucros[anos[0]], lucros[anos[-1]]
    if inicio <= 0 or fim <= 0:
        return None
    return (fim / inicio) ** (1 / (anos[-1] - anos[0])) - 1


def analisar(empresa: Empresa, preco: float | None, cfg: Lynch) -> Analise:
    """`preco` é o último preço por ação, em reais; None quando não há preço oficial."""
    anos = sorted(empresa.lucro_anual)[-6:]
    lucro = empresa.lucro_12m
    prejuizo = lucro is not None and lucro <= 0
    crescimento = _crescimento(empresa.lucro_anual, cfg.anos_minimos)

    pl = None
    if preco and empresa.acoes and lucro and lucro > 0:
        pl = preco / (lucro / empresa.acoes)
    peg = pl / (crescimento * 100) if pl is not None and crescimento and crescimento > 0 else None

    divida_patrimonio = None
    if not empresa.financeira and empresa.divida is not None and empresa.patrimonio:
        divida_patrimonio = empresa.divida / empresa.patrimonio

    ciclica = any(t in empresa.setor.lower() for t in CICLICOS)
    criterios: list[Criterio] = []
    alertas: list[str] = []

    if empresa.acoes is None:
        alertas.append("Quantidade de ações não conferida com o lucro por ação: empresa sem nota.")
    if len(anos) < cfg.anos_minimos:
        alertas.append(f"Menos de {cfg.anos_minimos} anos de lucro publicados.")
    insuficiente = empresa.acoes is None or len(anos) < cfg.anos_minimos or lucro is None

    if not insuficiente:
        positivos = sum(empresa.lucro_anual[a] > 0 for a in anos) / len(anos)
        altas = sum(empresa.lucro_anual[b] >= empresa.lucro_anual[a] > 0 for a, b in zip(anos, anos[1:]))
        constancia = 0.5 * positivos + 0.5 * altas / (len(anos) - 1)
        criterios.append(Criterio("Constância do lucro", 25 * constancia, 25,
                                  f"{positivos:.0%} dos anos com lucro; {altas} de {len(anos) - 1} anos em alta."))

        if crescimento is None:
            criterios.append(Criterio("Crescimento", 0, 15, "Prejuízo no primeiro ou no último ano."))
        else:
            pontos = 15 * _proporcional(crescimento, 0.0, 0.10)
            if crescimento > 0.50:
                pontos /= 2
                alertas.append("Crescimento acima de 50% ao ano: Lynch desconfia de ritmo que não se sustenta.")
            criterios.append(Criterio("Crescimento", pontos, 15,
                                      f"{crescimento:.1%} ao ano entre {anos[0]} e {anos[-1]}."))

        if pl is not None:
            if peg is None:
                criterios.append(Criterio("PEG", 0, 35, "Sem crescimento positivo, não há PEG."))
            elif ciclica and pl < cfg.pl_baixo_ciclica:
                alertas.append("Cíclica com P/L baixo: costuma indicar lucro no pico, não pechincha.")
                criterios.append(Criterio("PEG", 0, 35, f"P/L {pl:.1f} em setor cíclico: não soma pontos."))
            else:
                criterios.append(Criterio("PEG", 35 * _proporcional(peg, 2.0, 1.0), 35,
                                          f"P/L {pl:.1f} ÷ crescimento {crescimento:.1%} = {peg:.2f}."))

        if not empresa.financeira:
            if empresa.patrimonio is not None and empresa.patrimonio <= 0:
                criterios.append(Criterio("Dívida", 0, 20, "Patrimônio líquido negativo."))
            elif divida_patrimonio is not None:
                pontos = 20 * _proporcional(divida_patrimonio, cfg.divida_patrimonio_ruim, cfg.divida_patrimonio_boa)
                criterios.append(Criterio("Dívida", pontos, 20,
                                          f"Empréstimos ÷ patrimônio = {divida_patrimonio:.2f}."))

        estoques, receita = empresa.crescimento_estoques, empresa.crescimento_receita
        if estoques is not None and receita is not None:
            bom = estoques - receita <= cfg.folga_estoques
            criterios.append(Criterio("Estoques", 5 if bom else 0, 5,
                                      f"Estoques {estoques:+.0%} e vendas {receita:+.0%} no último ano."))
            if not bom:
                alertas.append("Estoques crescendo bem mais que as vendas.")

    maximo = sum(c.maximo for c in criterios)
    nota = 100 * sum(c.pontos for c in criterios) / maximo if maximo else None
    parcial = pl is None

    if insuficiente:
        categoria = INSUFICIENTE
    elif prejuizo or any(empresa.lucro_anual[a] <= 0 for a in anos[-3:]):
        categoria = "RECUPERAÇÃO"
    elif ciclica:
        categoria = "CÍCLICA"
    elif crescimento is not None and crescimento >= cfg.crescimento_rapido:
        categoria = "CRESCIMENTO RÁPIDO"
    elif crescimento is not None and crescimento >= cfg.crescimento_solido:
        categoria = "SÓLIDA"
    else:
        categoria = "CRESCIMENTO LENTO"

    if prejuizo:
        voto = REPROVA
        alertas.append("Prejuízo nos últimos doze meses: sem P/L e sem PEG.")
    elif insuficiente or preco is None:
        voto = SEM_DADO
    elif peg is not None and peg <= cfg.peg_maximo and nota is not None and nota >= cfg.nota_minima:
        voto = APROVA
    else:
        voto = REPROVA

    return Analise(empresa, preco, pl, crescimento, peg, divida_patrimonio, categoria, nota,
                   parcial, voto, tuple(criterios), tuple(alertas))
