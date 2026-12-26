"""Baixa o histórico e compara as regras com o BOVA11.  Uso: python -m terminal.testar"""
from __future__ import annotations

import datetime as dt
import pathlib

from terminal import atualizar, configuracao, servico
from terminal.indicadores import catalogo, coleta
from terminal.lynch import cvm

PRIMEIRO_BALANCO, PRIMEIRO_FCA, PRIMEIRO_PRECO, PRIMEIRO_INDICADOR = 2015, 2018, 2017, 2017


def baixar(pasta: pathlib.Path, avisar=print) -> list[str]:
    """Arquivos de anos encerrados não mudam: só baixa o que falta."""
    hoje = dt.date.today()
    falhas = []
    pedidos = []
    for tipo, primeiro, ultimo in (("dfp", PRIMEIRO_BALANCO, hoje.year - 1), ("fca", PRIMEIRO_FCA, hoje.year),
                                   ("fre", PRIMEIRO_BALANCO, hoje.year)):
        for ano in range(primeiro, ultimo + 1):
            nome = f"{tipo}_cia_aberta_{ano}.zip"
            pedidos.append((f"{cvm.ENDERECO}/DOC/{tipo.upper()}/DADOS/{nome}", pasta / "cvm" / nome))
    for ano in range(PRIMEIRO_PRECO, hoje.year + 1):
        pedidos.append((atualizar.B3.format(ano=ano), pasta / "b3" / f"COTAHIST_A{ano}.ZIP"))
    for url, destino in pedidos:
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino.exists():
            continue
        avisar(f"Baixando {destino.name}")
        falha = atualizar._baixar_arquivo(url, destino)
        if falha:
            falhas.append(f"{falha} — baixe {url} pelo navegador e salve em {destino.parent}")

    for indicador in catalogo.carregar():
        destino = pasta / "indicadores_historico"
        if coleta.ler_salvo(destino, indicador.id)[0] == hoje.isoformat():
            continue
        avisar(f"Histórico: {indicador.nome}")
        try:
            serie = coleta.baixar(indicador, hoje, desde=dt.date(PRIMEIRO_INDICADOR, 1, 1))
            if not serie:
                raise ValueError("resposta vazia")
            coleta.salvar(destino, indicador.id, serie, hoje.isoformat())
        except Exception as erro:
            falhas.append(f"{indicador.nome} (fora do veto no teste): {type(erro).__name__}")
    return falhas


if __name__ == "__main__":
    pasta = servico.pasta_dados()
    problemas = atualizar.atualizar(pasta) + baixar(pasta)
    servico.rodar_teste(pasta, configuracao.carregar(), print)
    print("\nTeste concluído." if not problemas else "\nTeste concluído com falhas:\n- " + "\n- ".join(problemas))
