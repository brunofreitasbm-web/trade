"""Empresas e balanços a partir dos dados abertos da CVM.

Fonte: https://dados.cvm.gov.br/dados/CIA_ABERTA/
Nada é estimado: o que não puder ser lido ou conferido fica vazio (None).
"""
from __future__ import annotations

import csv
import dataclasses
import pathlib
import re
import zipfile

import pandas as pd

ENDERECO = "https://dados.cvm.gov.br/dados/CIA_ABERTA"
CONTROLADOR = "Atribuído a Sócios da Empresa Controladora"
NAO_CONTROLADOR = "Participação dos Acionistas Não Controladores"
SETORES_FINANCEIROS = ("banco", "segur", "intermediação financeira", "arrendamento", "crédito imobiliário")
CODIGO_ACAO = re.compile(r"^[A-Z][A-Z0-9]{3}\d{1,2}$")


class DadosIndisponiveis(Exception):
    """Os arquivos oficiais necessários não estão na pasta."""


@dataclasses.dataclass(frozen=True)
class Empresa:
    cnpj: str
    nome: str
    setor: str
    codigos: tuple[str, ...]
    financeira: bool
    lucro_anual: dict[int, float]
    lucro_12m: float | None
    lpa_anual: float | None
    acoes: float | None
    patrimonio: float | None
    divida: float | None
    estoques: float | None
    crescimento_estoques: float | None
    crescimento_receita: float | None
    data_balanco: str


def _ler(pasta: pathlib.Path, pacote: str, membro: str, cnpjs: set[str]) -> pd.DataFrame:
    caminho = pasta / pacote
    if not caminho.exists():
        return pd.DataFrame()
    with zipfile.ZipFile(caminho) as z:
        if membro not in z.namelist():
            return pd.DataFrame()
        with z.open(membro) as arquivo:
            partes = pd.read_csv(
                arquivo, sep=";", encoding="latin-1", dtype=str,
                quoting=csv.QUOTE_NONE, chunksize=100_000,
            )
            filtradas = [p[p[p.columns[0]].isin(cnpjs)] for p in partes]
    return pd.concat(filtradas) if filtradas else pd.DataFrame()


def _demonstracao(pasta, tipo: str, ano: int, nome: str, cnpjs) -> pd.DataFrame:
    """Consolidado; para quem não publica consolidado (ou o entrega zerado), o individual."""
    pacote = f"{tipo}_cia_aberta_{ano}.zip"
    quadros = [_ler(pasta, pacote, f"{tipo}_cia_aberta_{nome}_{v}_{ano}.csv", cnpjs) for v in ("con", "ind")]
    consolidado, individual = quadros
    if not consolidado.empty:
        # há consolidados entregues com tudo zerado: valem como não publicados
        preenchido = consolidado.ORDEM_EXERC.str.startswith("ÚLT") & consolidado.VL_CONTA.astype(float).ne(0)
        consolidado = consolidado[consolidado.CNPJ_CIA.isin(consolidado.CNPJ_CIA[preenchido])]
    if consolidado.empty:
        quadro = individual
    elif individual.empty:
        quadro = consolidado
    else:
        quadro = pd.concat([consolidado, individual[~individual.CNPJ_CIA.isin(consolidado.CNPJ_CIA)]])
    if quadro.empty:
        return quadro
    quadro = quadro.copy()
    quadro["VERSAO"] = quadro.VERSAO.astype(int)
    quadro = quadro[quadro.VERSAO == quadro.groupby(["CNPJ_CIA", "DT_REFER"]).VERSAO.transform("max")]
    escala = quadro.ESCALA_MOEDA.map({"MIL": 1000.0, "UNIDADE": 1.0})
    valor = quadro.VL_CONTA.astype(float)
    # lucro por ação (3.99) já vem em reais por ação
    quadro["valor"] = valor.where(quadro.CD_CONTA.str.startswith("3.99"), valor * escala)
    quadro["atual"] = quadro.ORDEM_EXERC.str.startswith("ÚLT")
    return quadro


def _lucro(linhas: pd.DataFrame) -> float | None:
    """Lucro do controlador; se ausente ou zerado, o resultado do período.

    Zero exato significa coluna não preenchida (há comparativos inteiros zerados), não lucro nulo.
    """
    controlador = linhas[linhas.DS_CONTA.str.strip().eq(CONTROLADOR) & linhas.CD_CONTA.str.len().eq(7)]
    total = linhas[linhas.CD_CONTA.str.len().eq(4) & linhas.DS_CONTA.str.contains("Lucro", case=False)
                   & linhas.DS_CONTA.str.contains("Período", case=False)].sort_values("CD_CONTA")
    valor_total = float(total.valor.iloc[-1]) if not total.empty else None
    if not controlador.empty:
        valor = float(controlador.valor.iloc[0])
        if valor != 0:
            return valor
    return valor_total or None


def _lpa(linhas: pd.DataFrame) -> float | None:
    for codigo in ("3.99.01.01", "3.99.01.02", "3.99.01"):
        achado = linhas[linhas.CD_CONTA.eq(codigo)]
        if not achado.empty and float(achado.valor.iloc[0]) != 0:
            return float(achado.valor.iloc[0])
    return None


def _conta(linhas: pd.DataFrame, codigo: str, descricao: str) -> float | None:
    achado = linhas[linhas.CD_CONTA.eq(codigo) & linhas.DS_CONTA.str.strip().str.startswith(descricao)]
    return float(achado.valor.iloc[0]) if not achado.empty else None


def _patrimonio(passivo: pd.DataFrame) -> float | None:
    total = passivo[passivo.CD_CONTA.str.len().eq(4) & passivo.DS_CONTA.str.startswith("Patrimônio Líquido")]
    if total.empty:
        return None
    codigo = total.CD_CONTA.iloc[0]
    minoritarios = passivo[passivo.CD_CONTA.str.startswith(codigo + ".")
                           & passivo.DS_CONTA.str.strip().eq(NAO_CONTROLADOR)]
    return float(total.valor.iloc[0]) - (float(minoritarios.valor.iloc[0]) if not minoritarios.empty else 0.0)


def _divida(passivo: pd.DataFrame) -> float | None:
    partes = [_conta(passivo, c, "Empréstimos e Financiamentos") for c in ("2.01.04", "2.02.01")]
    validas = [p for p in partes if p is not None]
    return sum(validas) if validas else None


def _variacao(novo: float | None, antigo: float | None) -> float | None:
    if novo is None or not antigo or antigo < 0:
        return None
    return novo / antigo - 1


def _quantidade(capital: pd.DataFrame, cnpj: str, tesouraria: bool = True) -> float | None:
    if capital.empty:
        return None
    linhas = capital[capital.CNPJ_CIA == cnpj]
    if linhas.empty:
        return None
    ultima = linhas.assign(v=linhas.VERSAO.astype(int)).sort_values(["DT_REFER", "v"]).iloc[-1]
    total = float(ultima.QT_ACAO_TOTAL_CAP_INTEGR or 0)
    if tesouraria:
        total -= float(ultima.QT_ACAO_TOTAL_TESOURO or 0)
    return total if total > 0 else None


def _referencia(pasta: pathlib.Path, cnpjs: set[str]) -> dict[str, float]:
    """Capital integralizado do formulário de referência (FRE), em unidades de ações."""
    pacotes = sorted(pasta.glob("fre_cia_aberta_*.zip"))
    if not pacotes:
        return {}
    ano = pacotes[-1].stem.rsplit("_", 1)[1]
    tabela = _ler(pasta, pacotes[-1].name, f"fre_cia_aberta_capital_social_{ano}.csv", cnpjs)
    if tabela.empty:
        return {}
    tabela = tabela[tabela.Tipo_Capital.eq("Capital Integralizado")].assign(v=lambda t: t.Versao.astype(int))
    tabela = tabela.sort_values(["v", "Data_Autorizacao_Aprovacao"]).drop_duplicates("CNPJ_Companhia", keep="last")
    return {c: float(q) for c, q in zip(tabela.CNPJ_Companhia, tabela.Quantidade_Total_Acoes) if float(q) > 0}


def _escala_pela_referencia(informada: float | None, referencia: float | None) -> int | None:
    if not informada or not referencia:
        return None
    for escala in (1, 1000):
        if abs(informada * escala / referencia - 1) <= 0.10:
            return escala
    return None


def _escala_acoes(lucro: float | None, lpa: float | None, quantidade: float | None) -> int | None:
    """Algumas empresas informam a quantidade em milhares. Confere com lucro ÷ lucro por ação."""
    if not lucro or not lpa or not quantidade:
        return None
    razao = abs(lucro / lpa) / quantidade  # o sinal não importa para a escala
    for escala in (1, 1000):
        if 0.67 <= razao / escala <= 1.5:
            return escala
    return None


def _listadas(pasta: pathlib.Path) -> dict[str, set[str]]:
    pacotes = sorted(pasta.glob("fca_cia_aberta_*.zip"))
    if not pacotes:
        raise DadosIndisponiveis(f"Falta o formulário cadastral da CVM (fca) em {pasta}.")
    codigos: dict[str, set[str]] = {}
    with zipfile.ZipFile(pacotes[-1]) as z:
        membro = next(n for n in z.namelist() if "valor_mobiliario" in n)
        with z.open(membro) as arquivo:
            tabela = pd.read_csv(arquivo, sep=";", encoding="latin-1", dtype=str, quoting=csv.QUOTE_NONE)
    validas = tabela[
        tabela.Mercado.eq("Bolsa")
        & tabela.Valor_Mobiliario.str.startswith(("Ações", "Units"), na=False)
        & tabela.Data_Fim_Negociacao.isna()
    ]
    for linha in validas.itertuples():
        codigo = str(linha.Codigo_Negociacao).strip().upper()
        if CODIGO_ACAO.match(codigo):
            codigos.setdefault(linha.CNPJ_Companhia, set()).add(codigo)
    return codigos


PACOTES_ANUAIS = 5  # a análise de hoje; o teste histórico lê os demais


def carregar(pasta: pathlib.Path) -> list[Empresa]:
    pasta = pathlib.Path(pasta)
    anos = sorted(int(p.stem.rsplit("_", 1)[1]) for p in pasta.glob("dfp_cia_aberta_*.zip"))
    if not anos or not (pasta / "cad_cia_aberta.csv").exists():
        raise DadosIndisponiveis(
            f"Faltam os balanços anuais ou o cadastro da CVM em {pasta}. Rode: python -m terminal.atualizar"
        )
    anos = anos[-PACOTES_ANUAIS:]
    codigos = _listadas(pasta)
    cnpjs = set(codigos)

    cadastro = pd.read_csv(pasta / "cad_cia_aberta.csv", sep=";", encoding="latin-1", dtype=str,
                           quoting=csv.QUOTE_NONE)
    cadastro = cadastro[cadastro.CNPJ_CIA.isin(cnpjs)]
    cadastro = cadastro.sort_values("SIT", key=lambda s: s.eq("ATIVO")).drop_duplicates("CNPJ_CIA", keep="last")

    ultimo = anos[-1]
    resultados = [_demonstracao(pasta, "dfp", a, "DRE", cnpjs) for a in anos]
    resultado = pd.concat(resultados)
    resultado["ano"] = resultado.DT_FIM_EXERC.str[:4].astype(int)
    resultado["arquivo"] = resultado.DT_REFER
    trimestrais = {int(p.stem.rsplit("_", 1)[1]) for p in pasta.glob("itr_cia_aberta_*.zip")}
    # No início do ano só parte das empresas entregou o balanço novo: cada uma usa o seu último.
    # Havendo trimestral do ano seguinte, o prazo já passou e quem não entregou sai da lista.
    minimo = ultimo if ultimo + 1 in trimestrais else ultimo - 1
    recentes = [x for x in anos if x >= minimo]
    ativo = pd.concat([_demonstracao(pasta, "dfp", x, "BPA", cnpjs).assign(ano=x) for x in recentes])
    passivo = pd.concat([_demonstracao(pasta, "dfp", x, "BPP", cnpjs).assign(ano=x) for x in recentes])
    capital_anual = {x: _ler(pasta, f"dfp_cia_aberta_{x}.zip",
                             f"dfp_cia_aberta_composicao_capital_{x}.csv", cnpjs) for x in recentes}

    itr = {}  # ano -> (resultado, ativo, passivo, capital)
    for x in trimestrais & {a + 1 for a in recentes}:
        itr[x] = (*(_demonstracao(pasta, "itr", x, n, cnpjs) for n in ("DRE", "BPA", "BPP")),
                  _ler(pasta, f"itr_cia_aberta_{x}.zip", f"itr_cia_aberta_composicao_capital_{x}.csv", cnpjs))
    vazio = pd.DataFrame(columns=["CNPJ_CIA"])

    referencia = _referencia(pasta, cnpjs)

    empresas = []
    por_empresa = {c: g for c, g in resultado.groupby("CNPJ_CIA")}
    for linha in cadastro.itertuples():
        cnpj = linha.CNPJ_CIA
        dre = por_empresa.get(cnpj)
        if dre is None:
            continue
        lucros: dict[int, float] = {}
        # o arquivo mais novo reapresenta o ano anterior; vale a versão mais recente
        for (ano, _), grupo in sorted(dre.groupby(["ano", "arquivo"])):
            valor = _lucro(grupo)
            if valor is not None:
                lucros[int(ano)] = valor
        proprio = max(lucros, default=0)
        if proprio < minimo:
            continue
        tri_dre, tri_ativo, tri_passivo, capital_tri = itr.get(proprio + 1, (vazio,) * 4)

        do_ano = dre[dre.ano.eq(proprio) & dre.atual]
        setor = str(linha.SETOR_ATIV)
        financeira = any(t in setor.lower() for t in SETORES_FINANCEIROS)
        ativo_anual = ativo[(ativo.CNPJ_CIA == cnpj) & (ativo.ano == proprio)]
        passivo_anual = passivo[(passivo.CNPJ_CIA == cnpj) & (passivo.ano == proprio)]
        data = str(passivo_anual.DT_FIM_EXERC.max()) if not passivo_anual.empty else f"{proprio}-12-31"

        lucro_12m = lucros[proprio]
        balanco_ativo = ativo_anual[ativo_anual.atual] if not ativo_anual.empty else ativo_anual
        balanco_passivo = passivo_anual[passivo_anual.atual] if not passivo_anual.empty else passivo_anual
        recente = tri_dre[tri_dre.CNPJ_CIA == cnpj]
        if not recente.empty:
            fim = recente[recente.atual].DT_FIM_EXERC.max()
            if pd.notna(fim) and fim > data:
                acumulado = {}
                for atual in (True, False):
                    lado = recente[recente.atual == atual]
                    lado = lado[lado.DT_FIM_EXERC == lado.DT_FIM_EXERC.max()]
                    lado = lado[lado.DT_INI_EXERC == lado.DT_INI_EXERC.min()]
                    acumulado[atual] = _lucro(lado) if not lado.empty else None
                if None not in acumulado.values():
                    lucro_12m = lucros[proprio] + acumulado[True] - acumulado[False]
                    a = tri_ativo[(tri_ativo.CNPJ_CIA == cnpj)]
                    p = tri_passivo[(tri_passivo.CNPJ_CIA == cnpj)]
                    if not p.empty:
                        balanco_ativo = a[a.atual & a.DT_FIM_EXERC.eq(fim)]
                        balanco_passivo = p[p.atual & p.DT_FIM_EXERC.eq(fim)]
                        data = str(fim)

        lpa = _lpa(do_ano)
        anual = capital_anual[proprio]
        recente_qtd = capital_tri if _quantidade(capital_tri, cnpj) else anual
        quantidade = _quantidade(recente_qtd, cnpj)
        escala = (_escala_pela_referencia(_quantidade(recente_qtd, cnpj, tesouraria=False), referencia.get(cnpj))
                  or _escala_acoes(lucros[proprio], lpa, _quantidade(anual, cnpj)))

        anterior = do_ano, dre[dre.ano.eq(proprio - 1) & dre.arquivo.str.startswith(str(proprio))]
        receitas = [_conta(q, "3.01", "") for q in anterior]
        estoques_anuais = [None, None]
        if not financeira and not ativo_anual.empty:
            estoques_anuais = [_conta(ativo_anual[ativo_anual.atual == v], "1.01.04", "Estoques") for v in (True, False)]

        empresas.append(Empresa(
            cnpj=cnpj,
            nome=str(linha.DENOM_SOCIAL),
            setor=setor,
            codigos=tuple(sorted(codigos[cnpj])),
            financeira=financeira,
            lucro_anual=lucros,
            lucro_12m=lucro_12m,
            lpa_anual=lpa,
            acoes=quantidade * escala if escala and quantidade else None,
            patrimonio=_patrimonio(balanco_passivo) if not balanco_passivo.empty else None,
            divida=None if financeira or balanco_passivo.empty else _divida(balanco_passivo),
            estoques=None if financeira or balanco_ativo.empty else _conta(balanco_ativo, "1.01.04", "Estoques"),
            crescimento_estoques=_variacao(*estoques_anuais),
            crescimento_receita=_variacao(*receitas),
            data_balanco=data,
        ))
    return empresas
