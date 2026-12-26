"""Acesso HTTP a fontes públicas, com tempo limite e poucas tentativas."""
from __future__ import annotations

import time

import requests

CABECALHOS = {"User-Agent": "Mozilla/5.0 (terminal local; uso pessoal)"}
TEMPO_LIMITE = 60
TENTATIVAS = 3


def buscar(url: str, *, corpo: dict | None = None) -> requests.Response:
    """GET (ou POST com `corpo`). Levanta erro após as tentativas."""
    for tentativa in range(TENTATIVAS):
        try:
            if corpo is None:
                resposta = requests.get(url, headers=CABECALHOS, timeout=TEMPO_LIMITE)
            else:
                resposta = requests.post(url, json=corpo, headers=CABECALHOS, timeout=TEMPO_LIMITE)
            resposta.raise_for_status()
            return resposta
        except requests.RequestException:
            if tentativa == TENTATIVAS - 1:
                raise
            time.sleep(2 ** (tentativa + 1))
    raise AssertionError("inalcançável")
