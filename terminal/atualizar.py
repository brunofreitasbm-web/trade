"""Baixa os arquivos oficiais e prepara a base local.  Uso: python -m terminal.atualizar"""
from __future__ import annotations

import datetime as dt
import pathlib
import time
import zipfile

from terminal import configuracao, rede, servico
from terminal.indicadores import catalogo, coleta
from terminal.lynch import cvm

B3 = "https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_A{ano}.ZIP"
VALIDADE_HORAS = 24


def _baixar_arquivo(url: str, destino: pathlib.Path) -> str | None:
    """Devolve a descrição do erro, ou None. Não substitui um arquivo bom por um ruim."""
    if destino.exists() and time.time() - destino.stat().st_mtime < VALIDADE_HORAS * 3600:
        return None
    try:
        conteudo = rede.buscar(url).content
        provisorio = destino.with_suffix(destino.suffix + ".tmp")
        provisorio.write_bytes(conteudo)
        if destino.suffix.lower() == ".zip" and not zipfile.is_zipfile(provisorio):
            provisorio.unlink()
            return f"{destino.name}: a resposta não é um arquivo válido"
        provisorio.replace(destino)
    except Exception as erro:  # uma fonte fora do ar não impede as outras
        return f"{destino.name}: {type(erro).__name__}"
    return None


def atualizar(pasta: pathlib.Path, avisar=print) -> list[str]:
    """Atualiza tudo e devolve a lista de falhas."""
    hoje = dt.date.today()
    falhas: list[str] = []
    cvm_pasta, b3_pasta = pasta / "cvm", pasta / "b3"
    cvm_pasta.mkdir(parents=True, exist_ok=True)
    b3_pasta.mkdir(parents=True, exist_ok=True)

    base = cvm.ENDERECO
    arquivos = {"cad_cia_aberta.csv": f"{base}/CAD/DADOS/cad_cia_aberta.csv"}
    for ano in range(hoje.year - 5, hoje.year):
        arquivos[f"dfp_cia_aberta_{ano}.zip"] = f"{base}/DOC/DFP/DADOS/dfp_cia_aberta_{ano}.zip"
    # o ano anterior cobre os meses em que o ano novo ainda não foi publicado
    for tipo in ("itr", "fca", "fre"):
        for ano in (hoje.year - 1, hoje.year):
            arquivos[f"{tipo}_cia_aberta_{ano}.zip"] = f"{base}/DOC/{tipo.upper()}/DADOS/{tipo}_cia_aberta_{ano}.zip"
    for nome, url in arquivos.items():
        avisar(f"CVM: {nome}")
        falha = _baixar_arquivo(url, cvm_pasta / nome)
        if falha:
            falhas.append(falha)

    avisar("B3: cotações")
    anos_b3 = [hoje.year - 1, hoje.year]  # momentum e volatilidade pedem doze meses
    for ano in anos_b3:
        destino = b3_pasta / f"COTAHIST_A{ano}.ZIP"
        if ano < hoje.year - 1 or (ano < hoje.year and destino.exists() and hoje.month > 1):
            continue  # o ano encerrado não muda mais
        falha = _baixar_arquivo(B3.format(ano=ano), destino)
        if falha:
            falhas.append(f"{falha}. A B3 às vezes bloqueia o download automático: baixe pelo navegador "
                          f"{B3.format(ano=ano)} e salve em {b3_pasta}.")

    for indicador in catalogo.carregar():
        avisar(f"Indicador: {indicador.nome}")
        try:
            serie = coleta.baixar(indicador, hoje)
            if not serie:
                raise ValueError("resposta vazia")
            coleta.salvar(pasta / "indicadores", indicador.id, serie, hoje.isoformat())
        except Exception as erro:
            falhas.append(f"{indicador.nome}: {type(erro).__name__}")

    avisar("Lendo os balanços")
    try:
        servico.salvar_empresas(pasta, cvm.carregar(cvm_pasta), hoje.isoformat())
    except cvm.DadosIndisponiveis as erro:
        falhas.append(str(erro))
    avisar("Calculando os seis votos")
    try:
        servico.calcular_votos(pasta, configuracao.carregar())
    except Exception as erro:  # sem votos a tela avisa; o resto continua valendo
        falhas.append(f"Votos das estratégias: {type(erro).__name__}: {erro}")
    return falhas


if __name__ == "__main__":
    problemas = atualizar(servico.pasta_dados())
    print("\nConcluído." if not problemas else "\nConcluído com falhas:\n- " + "\n- ".join(problemas))
