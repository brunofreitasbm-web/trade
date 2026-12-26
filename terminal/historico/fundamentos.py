"""Contas de cada exercício, como entregues naquele ano, e a data em que a CVM as recebeu.

Base do teste histórico: cada balanço só pode ser usado depois de `recebido`. Se a empresa
reapresentou o exercício no mesmo pacote anual, vale a última versão (limitação conhecida).
"""
from __future__ import annotations

import csv
import dataclasses
import pathlib
import zipfile

import pandas as pd

from terminal.lynch import cvm
from terminal.lynch.ranking import nome_setor


@dataclasses.dataclass(frozen=True)
class Exercicio:
    ano: int
    recebido: str
    lucro: float | None = None
    patrimonio: float | None = None
    ativo: float | None = None
    ativo_circulante: float | None = None
    passivo_circulante: float | None = None
    caixa: float | None = None
    estoques: float | None = None
    imobilizado: float | None = None
    divida: float | None = None
    divida_longa: float | None = None
    receita: float | None = None
    lucro_bruto: float | None = None
    ebit: float | None = None
    caixa_operacional: float | None = None
    investimento: float | None = None
    acoes: float | None = None


@dataclasses.dataclass
class Historico:
    cnpj: str
    nome: str
    setor: str
    financeira: bool
    codigos: tuple[str, ...]
    exercicios: dict[int, Exercicio]


def _codigos(pasta: pathlib.Path) -> dict[str, set[str]]:
    """Todos os códigos que a empresa já declarou, inclusive de quem saiu da bolsa."""
    codigos: dict[str, set[str]] = {}
    for pacote in sorted(pasta.glob("fca_cia_aberta_*.zip")):
        with zipfile.ZipFile(pacote) as z:
            membro = next(n for n in z.namelist() if "valor_mobiliario" in n)
            with z.open(membro) as arquivo:
                tabela = pd.read_csv(arquivo, sep=";", encoding="latin-1", dtype=str, quoting=csv.QUOTE_NONE)
        if "Codigo_Negociacao" not in tabela:
            continue
        validas = tabela[tabela.Mercado.eq("Bolsa")
                         & tabela.Valor_Mobiliario.str.startswith(("Ações", "Units"), na=False)]
        for linha in validas.itertuples():
            codigo = str(linha.Codigo_Negociacao).strip().upper()
            if cvm.CODIGO_ACAO.match(codigo):
                codigos.setdefault(linha.CNPJ_Companhia, set()).add(codigo)
    return codigos


def acoes_na_data(capital: list[tuple[str, float]], data: str) -> float | None:
    """Capital integralizado em vigor na data (o formulário também traz aprovações posteriores)."""
    anteriores = [par for par in capital if par[0] <= data]
    return max(anteriores)[1] if anteriores else None


def _capital(pasta: pathlib.Path, cnpjs) -> dict[str, list[tuple[str, float]]]:
    capital: dict[str, list[tuple[str, float]]] = {}
    for pacote in sorted(pasta.glob("fre_cia_aberta_*.zip")):
        ano = pacote.stem.rsplit("_", 1)[1]
        tabela = cvm._ler(pasta, pacote.name, f"fre_cia_aberta_capital_social_{ano}.csv", cnpjs)
        if tabela.empty:
            continue
        for linha in tabela[tabela.Tipo_Capital.eq("Capital Integralizado")].itertuples():
            quantidade = float(linha.Quantidade_Total_Acoes or 0)
            if quantidade > 0:
                capital.setdefault(linha.CNPJ_Companhia, []).append(
                    (str(linha.Data_Autorizacao_Aprovacao), quantidade))
    return capital


def _entregas(pasta: pathlib.Path, ano: int, cnpjs) -> dict[str, str]:
    indice = cvm._ler(pasta, f"dfp_cia_aberta_{ano}.zip", f"dfp_cia_aberta_{ano}.csv", cnpjs)
    if indice.empty:
        return {}
    return indice.groupby("CNPJ_CIA").DT_RECEB.min().to_dict()


def _por_empresa(quadro: pd.DataFrame) -> dict[str, pd.DataFrame]:
    if quadro.empty:
        return {}
    return dict(tuple(quadro[quadro.atual].groupby("CNPJ_CIA")))


def _soma(linhas: pd.DataFrame, codigos: tuple[str, ...]) -> float | None:
    achado = linhas[linhas.CD_CONTA.isin(codigos)]
    return float(achado.valor.sum()) if not achado.empty else None


def _investimento(fluxo: pd.DataFrame) -> float | None:
    """Saídas de caixa para imobilizado e intangível, pela descrição das contas de investimento."""
    linhas = fluxo[fluxo.CD_CONTA.str.startswith("6.02.")
                   & fluxo.DS_CONTA.str.contains("imobiliz|intang", case=False, regex=True)]
    saidas = linhas.valor[linhas.valor < 0]
    return float(-saidas.sum()) if not saidas.empty else None


def _exercicio(ano, recebido, financeira, dre, bpa, bpp, dfc, acoes) -> Exercicio:
    campos = {"lucro": cvm._lucro(dre), "acoes": acoes}
    if not bpp.empty:
        campos["patrimonio"] = cvm._patrimonio(bpp)
    if not bpa.empty:
        campos["ativo"] = _soma(bpa, ("1",))
    if not dfc.empty:
        campos["caixa_operacional"] = _soma(dfc, ("6.01",))
        campos["investimento"] = _investimento(dfc)
    # bancos e seguradoras usam outro plano de contas
    if not financeira:
        campos["receita"] = cvm._conta(dre, "3.01", "")
        campos["lucro_bruto"] = cvm._conta(dre, "3.03", "")
        campos["ebit"] = cvm._conta(dre, "3.05", "")
        if not bpa.empty:
            campos["ativo_circulante"] = _soma(bpa, ("1.01",))
            campos["caixa"] = _soma(bpa, ("1.01.01", "1.01.02"))
            campos["estoques"] = cvm._conta(bpa, "1.01.04", "Estoques")
            campos["imobilizado"] = _soma(bpa, ("1.02.03",))
        if not bpp.empty:
            campos["passivo_circulante"] = _soma(bpp, ("2.01",))
            campos["divida"] = cvm._divida(bpp)
            campos["divida_longa"] = _soma(bpp, ("2.02.01",))
    return Exercicio(ano=ano, recebido=recebido, **campos)


def carregar(pasta: pathlib.Path, avisar=lambda _: None, desde: int = 0) -> dict[str, Historico]:
    pasta = pathlib.Path(pasta)
    codigos = _codigos(pasta)
    cnpjs = set(codigos)
    cadastro = pd.read_csv(pasta / "cad_cia_aberta.csv", sep=";", encoding="latin-1", dtype=str,
                           quoting=csv.QUOTE_NONE)
    cadastro = cadastro[cadastro.CNPJ_CIA.isin(cnpjs)]
    cadastro = cadastro.sort_values("SIT", key=lambda s: s.eq("ATIVO")).drop_duplicates("CNPJ_CIA", keep="last")
    base = {}
    for linha in cadastro.itertuples():
        setor = str(linha.SETOR_ATIV)
        base[linha.CNPJ_CIA] = Historico(
            linha.CNPJ_CIA, str(linha.DENOM_SOCIAL), nome_setor(setor),
            any(t in setor.lower() for t in cvm.SETORES_FINANCEIROS),
            tuple(sorted(codigos[linha.CNPJ_CIA])), {})

    capital_social = _capital(pasta, cnpjs)
    anos = sorted(int(p.stem.rsplit("_", 1)[1]) for p in pasta.glob("dfp_cia_aberta_*.zip"))
    for ano in (a for a in anos if a >= desde):
        avisar(f"Balanços de {ano}")
        entregas = _entregas(pasta, ano, cnpjs)
        quadros = {n: _por_empresa(cvm._demonstracao(pasta, "dfp", ano, n, cnpjs))
                   for n in ("DRE", "BPA", "BPP", "DFC_MI", "DFC_MD")}
        capital = cvm._ler(pasta, f"dfp_cia_aberta_{ano}.zip", f"dfp_cia_aberta_composicao_capital_{ano}.csv", cnpjs)
        vazio = pd.DataFrame(columns=["CD_CONTA", "DS_CONTA", "valor"])
        for cnpj, dre in quadros["DRE"].items():
            if cnpj not in base or cnpj not in entregas:
                continue
            quantidade = cvm._quantidade(capital, cnpj)
            oficial = acoes_na_data(capital_social.get(cnpj, []), f"{ano}-12-31")
            escala = cvm._escala_pela_referencia(cvm._quantidade(capital, cnpj, tesouraria=False), oficial) \
                or cvm._escala_acoes(cvm._lucro(dre), cvm._lpa(dre), quantidade)
            dfc = quadros["DFC_MI"].get(cnpj, quadros["DFC_MD"].get(cnpj, vazio))
            base[cnpj].exercicios[ano] = _exercicio(
                ano, entregas[cnpj], base[cnpj].financeira, dre,
                quadros["BPA"].get(cnpj, vazio), quadros["BPP"].get(cnpj, vazio), dfc,
                quantidade * escala if quantidade and escala else oficial if quantidade is None else None)
    return {c: h for c, h in base.items() if h.exercicios}
