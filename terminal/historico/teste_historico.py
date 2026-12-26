"""Compara as regras do aplicativo com o BOVA11 no passado.

Simplificações que o resultado carrega: sem dividendos (o BOVA11 os inclui, o que desfavorece as
estratégias), dinheiro parado rende zero, pesos iguais repostos sem custo, ação que deixou de ser
negociada fica no último preço e reapresentações dentro do mesmo ano usam a última versão.
"""
from __future__ import annotations

import datetime as dt

from terminal.configuracao import Configuracao
from terminal.estrategias import tendencia, votos
from terminal.historico import motor
from terminal.indicadores import vento

PERIODOS = (("Todo o período", "0000", "9999"), ("Até 2023", "0000", "2023-12-31"),
            ("2024 em diante", "2024-01-01", "9999"))


def _periodos(curva):
    saida = {}
    for nome, de, ate in PERIODOS:
        trecho = [p for p in curva if de <= p[0] <= ate]
        if len(trecho) > 1:
            saida[nome] = motor.resumir(trecho)
    return saida


def _semanal(curva):
    """Último ponto de cada semana, para o gráfico."""
    semanas = {dt.date.fromisoformat(d).isocalendar()[:2]: (d, round(v, 5)) for d, v in curva}
    return list(semanas.values())


def executar(base: dict, mercado: motor.Mercado, cfg: Configuracao, inicio: str = "2019-04-01",
             avisar=lambda _: None, series_indicadores: list | None = None) -> dict:
    """`series_indicadores`: [(Indicador, série longa)]; com elas, testa também o veto do setor."""
    datas = [d for d in motor.datas_de_revisao(mercado.calendario) if d >= inicio]
    if not datas or motor.INDICE not in mercado.ajustadas:
        raise ValueError("Faltam cotações (incluindo o BOVA11) para o período do teste.")
    dias = [d for d in mercado.calendario if d >= datas[0]]
    votos_por_data = {}
    for data in datas:
        avisar(f"Votos de {data}")
        votos_por_data[data] = motor.votar(base, mercado, data, cfg)

    indice = mercado.ajustadas[motor.INDICE]
    memoria = {}

    def mercado_em_alta(data):
        if data not in memoria:
            memoria[data] = tendencia.em_alta(indice, data) is True
        return memoria[data]

    e = cfg.estrategias

    def carteiras(regra, faixa=lambda volume: True):
        return [(d, sorted(v.codigo for v in votos_por_data[d].values() if regra(v.votos) and faixa(v.volume_medio)))
                for d in datas]

    def completa(v):
        return votos.aprovado(v, e.votos_minimos)

    entradas = motor.sinais(mercado)
    sempre = entradas["Sem sinal técnico"]
    livre = lambda data: True
    variantes = []

    setor_de = {c: h.setor for h in base.values() for c in h.codigos}
    ventos: dict = {}

    def vetado(codigo, data):
        """O vento é reavaliado uma vez por mês, com o que já tinha sido divulgado."""
        chave = (setor_de.get(codigo, ""), data[:7])
        if chave not in ventos:
            quando = dt.date.fromisoformat(data[:7] + "-01")
            itens = [(i, vento.conhecida_em(s, quando, i.atraso_dias)) for i, s in series_indicadores]
            situacao, _ = vento.do_setor(chave[0], itens, quando, cfg.indicadores.tolerancia,
                                         cfg.indicadores.minimo_validos)
            ventos[chave] = situacao == vento.CONTRA
        return ventos[chave]

    def rodar(grupo, nome, lista, sinal=sempre, freio=livre, custo=e.custo_por_lado, vagas=e.vagas_minimas,
              veto=None):
        avisar(f"Simulando: {nome}")
        r = motor.simular(mercado.ajustadas, lista, dias, sinal, freio, custo, vagas, mercado.incertos, veto)
        variantes.append({
            "grupo": grupo, "nome": nome, "periodos": _periodos(r.curva), "curva": _semanal(r.curva),
            "compras": r.compras, "posicoes_medias": round(r.posicoes_medias, 1),
            "acoes_por_revisao": round(sum(len(c) for _, c in lista) / len(lista), 1),
            "revisoes_vazias": sum(not c for _, c in lista),
        })

    for nome, sinal in entradas.items():
        rodar("Regra completa", f"{nome}", carteiras(completa), sinal)
        rodar("Regra completa", f"{nome}, com freio de mercado", carteiras(completa), sinal, mercado_em_alta)
        if series_indicadores:
            rodar("Com veto do setor", f"{nome}, com veto do setor", carteiras(completa), sinal, veto=vetado)
    for chave, nome in votos.NOMES.items():
        rodar("Cada estratégia sozinha", nome, carteiras(lambda v, c=chave: v[c] == votos.APROVA))
    rodar("Por tamanho de negociação", "Regra completa, muito negociadas",
          carteiras(completa, lambda v: v >= e.liquidez_alta))
    rodar("Por tamanho de negociação", "Regra completa, pouco negociadas",
          carteiras(completa, lambda v: v < e.liquidez_alta))
    rodar("Referências", "Todas as ações líquidas", carteiras(lambda v: True), vagas=1)
    rodar("Referências", "BOVA11 (índice)", [(datas[0], [motor.INDICE])], custo=e.custo_por_lado, vagas=1)

    return {
        "de": dias[0], "ate": dias[-1], "variantes": variantes,
        "revisoes": [{"data": d, "avaliadas": len(votos_por_data[d]),
                      "aprovadas": sorted(v.codigo for v in votos_por_data[d].values() if completa(v.votos))}
                     for d in datas],
        "parametros": e.model_dump(),
    }
