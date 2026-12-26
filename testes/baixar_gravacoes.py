"""Recorta, dos arquivos oficiais da CVM já baixados, as linhas de poucas empresas reais.

Os recortes ficam em testes/dados/cvm e alimentam os testes. Nada é inventado nem alterado.
Fonte: https://dados.cvm.gov.br/dados/CIA_ABERTA/
"""
import io
import pathlib
import sys
import zipfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
ORIGEM = RAIZ / "dados" / "cvm"
DESTINO = RAIZ / "testes" / "dados" / "cvm"
CNPJS = (
    "33.000.167/0001-01",  # Petrobras
    "60.872.504/0001-23",  # Itaú Unibanco
    "84.429.695/0001-11",  # WEG
    "47.960.950/0001-21",  # Magazine Luiza
    "33.592.510/0001-54",  # Vale
    "00.000.000/0001-91",  # Banco do Brasil: não preenche o lucro por ação
    "28.195.667/0001-06",  # ABC Brasil: comparativo de 2024 zerado no arquivo de 2025
    "02.421.421/0001-11",  # TIM: consolidado zerado, valores no individual
    "04.423.567/0001-21",  # Eneva: informa a quantidade de ações em milhares
)
PARTES = ("DRE_con", "DRE_ind", "BPA_con", "BPA_ind", "BPP_con", "BPP_ind", "DFC_MI_con", "DFC_MI_ind", "composicao_capital", "valor_mobiliario", "capital_social_2")


def filtrar(linhas):
    cabecalho = next(linhas)
    yield cabecalho
    for linha in linhas:
        if linha.split(";", 1)[0] in CNPJS:
            yield linha


def recortar():
    DESTINO.mkdir(parents=True, exist_ok=True)
    for arquivo in sorted(ORIGEM.glob("*.zip")):
        tipo, ano = arquivo.stem.split("_")[0], int(arquivo.stem[-4:])
        if ano < {"dfp": 2021, "fca": 2025}.get(tipo, 0):  # o histórico longo não entra nos testes
            continue
        with zipfile.ZipFile(arquivo) as entrada, zipfile.ZipFile(
            DESTINO / arquivo.name, "w", zipfile.ZIP_DEFLATED
        ) as saida:
            for nome in entrada.namelist():
                if any(parte in nome for parte in PARTES) or nome == f"{arquivo.stem}.csv" and nome.startswith("dfp"):
                    with entrada.open(nome) as bruto:
                        texto = io.TextIOWrapper(bruto, encoding="latin-1", newline="")
                        saida.writestr(nome, "".join(filtrar(texto)).encode("latin-1"))
    with open(ORIGEM / "cad_cia_aberta.csv", encoding="latin-1", newline="") as entrada:
        nomes = entrada.readline().rstrip("\r\n").split(";")
        # só as colunas usadas pelo app: o cadastro também traz contatos de pessoas
        posicoes = [nomes.index(c) for c in ("CNPJ_CIA", "DENOM_SOCIAL", "SIT", "SETOR_ATIV")]
        linhas = [campos for campos in (l.rstrip("\r\n").split(";") for l in entrada) if campos[posicoes[0]] in CNPJS]
    conteudo = "".join(";".join(campos[i] for i in posicoes) + "\n" for campos in (nomes, *linhas))
    (DESTINO / "cad_cia_aberta.csv").write_text(conteudo, encoding="latin-1")


def recortar_b3(codigos=("PETR4", "WEGE3", "ITUB4", "BOVA11")):
    """Linhas reais da B3 para os testes; ficam fora do Git."""
    arquivos = sorted((RAIZ / "dados" / "b3").glob("COTAHIST_A*.ZIP"))[-2:]
    destino = RAIZ / "testes" / "gravacoes"
    destino.mkdir(exist_ok=True)
    linhas = []
    for arquivo in arquivos:
        with zipfile.ZipFile(arquivo) as z, z.open(z.namelist()[0]) as bruto:
            linhas += [l for l in bruto if l[:2] == b"01" and l[12:24].strip().decode() in codigos and l[24:27] == b"010"]
    (destino / "cotahist.txt").write_bytes(b"".join(linhas))


if __name__ == "__main__":
    if "--b3" in sys.argv:
        recortar_b3()
    else:
        recortar()
