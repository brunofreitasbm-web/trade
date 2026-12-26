"""Um leitor por formato oficial. Toda série sai como [(data, valor)] em ordem."""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import pathlib

from terminal import rede
from terminal.indicadores.catalogo import Indicador

Serie = list[tuple[dt.date, float]]
SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados?formato=json&dataInicial={inicio}&dataFinal={fim}"
FOCUS = ("https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais?$top=600"
         "&$format=json&$filter=Indicador%20eq%20%27Selic%27%20and%20DataReferencia%20eq%20%27{ano}%27"
         "%20and%20baseCalculo%20eq%200&$orderby=Data%20desc")
IBGE = "https://servicodados.ibge.gov.br/api/v3/"
COMEX = "https://api-comexstat.mdic.gov.br/general"
ONS = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/ear_subsistema_di/EAR_DIARIO_SUBSISTEMA_{ano}.csv"
ANP = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/ppgn-el/producao-petroleo-m3.csv"
MESES = ("JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ")


def ler_sgs(bruto: list, ate: dt.date) -> Serie:
    serie = [(dt.datetime.strptime(i["data"], "%d/%m/%Y").date(), float(i["valor"]))
             for i in bruto if i.get("valor") not in (None, "")]
    return sorted(p for p in serie if p[0] <= ate)


def ler_ibge(bruto: list) -> Serie:
    valores = bruto[0]["resultados"][0]["series"][0]["serie"]
    serie = []
    for periodo, valor in valores.items():
        try:
            serie.append((dt.date(int(periodo[:4]), int(periodo[4:6]), 1), float(valor)))
        except ValueError:  # o IBGE usa "..." e "-" para dado ausente
            continue
    return sorted(serie)


def ler_focus(bruto: dict) -> Serie:
    return sorted((dt.date.fromisoformat(i["Data"]), float(i["Mediana"])) for i in bruto["value"])


def ler_comexstat(bruto: dict, metrica: str) -> Serie:
    return sorted((dt.date(int(i["year"]), int(i["monthNumber"]), 1), float(i[metrica]))
                  for i in bruto["data"]["list"])


def ler_ons_reservatorios(texto: str) -> Serie:
    somas: dict[str, list[float]] = {}
    for linha in csv.DictReader(io.StringIO(texto), delimiter=";"):
        if linha["ear_verif_subsistema_mwmes"] and linha["ear_max_subsistema"]:
            soma = somas.setdefault(linha["ear_data"], [0.0, 0.0, 0])
            soma[0] += float(linha["ear_verif_subsistema_mwmes"])
            soma[1] += float(linha["ear_max_subsistema"])
            soma[2] += 1
    completos = max((s[2] for s in somas.values()), default=0)  # dia com todos os subsistemas
    return sorted((dt.date.fromisoformat(d[:10]), 100 * s[0] / s[1])
                  for d, s in somas.items() if s[2] == completos and s[1])


def ler_anp(texto: str) -> Serie:
    totais: dict[dt.date, float] = {}
    leitor = csv.reader(io.StringIO(texto), delimiter=";")
    next(leitor)
    for campos in leitor:
        if len(campos) < 7 or not campos[0].isdigit():
            continue
        mes = dt.date(int(campos[0]), MESES.index(campos[1]) + 1, 1)
        totais[mes] = totais.get(mes, 0.0) + float(campos[6].replace(",", ".") or 0)
    # o arquivo traz meses futuros zerados
    return sorted((d, v) for d, v in totais.items() if v > 0)


def baixar(indicador: Indicador, hoje: dt.date, desde: dt.date | None = None) -> Serie:
    """Dois anos para a tela; `desde` pede o histórico longo do teste."""
    inicio = desde or dt.date(hoje.year - 2, 1, 1)
    if indicador.tipo == "sgs":
        url = SGS.format(codigo=indicador.codigo, inicio=f"{inicio:%d/%m/%Y}", fim=f"{hoje:%d/%m/%Y}")
        return ler_sgs(rede.buscar(url).json(), ate=hoje)
    if indicador.tipo == "ibge":
        caminho = indicador.caminho.replace("/periodos/-30/", "/periodos/-140/") if desde else indicador.caminho
        return ler_ibge(rede.buscar(IBGE + caminho).json())
    if indicador.tipo == "focus":
        if not desde:
            return ler_focus(rede.buscar(FOCUS.format(ano=hoje.year + 1)).json())
        serie: Serie = []  # em cada ano passado, a expectativa para o ano seguinte
        for ano in range(desde.year, hoje.year + 1):
            pontos = ler_focus(rede.buscar(FOCUS.format(ano=ano + 1).replace("$top=600", "$top=2000")).json())
            serie += [p for p in pontos if p[0].year == ano]
        return serie
    if indicador.tipo == "comexstat":
        corpo = {"flow": "export", "monthDetail": True,
                 "period": {"from": f"{inicio:%Y-%m}", "to": f"{hoje:%Y-%m}"},
                 "filters": [{"filter": "heading", "values": [str(indicador.codigo)]}],
                 "details": ["heading"], "metrics": ["metricKG"]}
        return ler_comexstat(rede.buscar(COMEX, corpo=corpo).json(), "metricKG")
    if indicador.tipo == "ons":
        serie = []
        for ano in range(desde.year if desde else hoje.year - 1, hoje.year + 1):
            serie += ler_ons_reservatorios(rede.buscar(ONS.format(ano=ano)).content.decode("utf-8-sig"))
        return sorted(serie)
    if indicador.tipo == "anp":
        return [p for p in ler_anp(rede.buscar(ANP).content.decode("utf-8-sig")) if p[0] >= inicio]
    raise ValueError(f"tipo desconhecido: {indicador.tipo}")


def salvar(pasta: pathlib.Path, ident: str, serie: Serie, obtido_em: str) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    conteudo = {"obtido_em": obtido_em, "serie": [[d.isoformat(), v] for d, v in serie]}
    (pasta / f"{ident}.json").write_text(json.dumps(conteudo), encoding="utf-8")


def ler_salvo(pasta: pathlib.Path, ident: str) -> tuple[str | None, Serie]:
    """(quando foi obtido, série). Sem arquivo: (None, [])."""
    arquivo = pasta / f"{ident}.json"
    if not arquivo.exists():
        return None, []
    conteudo = json.loads(arquivo.read_text(encoding="utf-8"))
    return conteudo["obtido_em"], [(dt.date.fromisoformat(d), v) for d, v in conteudo["serie"]]
