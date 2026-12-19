"""Catálogo e download dos arquivos do ONS.

O catálogo (CKAN) lista os arquivos Parquet de cada conjunto; o download é
feito no bucket público do ONS, sem conta. Falhas de rede são tentadas de novo
algumas vezes antes de interromper a coleta.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime

from .fontes import Conjunto

CATALOGO = "https://dados.ons.org.br/api/3/action/package_show?id={id}"
AGENTE = "asymptora-dados (+https://github.com/asymptora/dados)"
_PERIODO = re.compile(r"_(\d{4})(?:_(\d{2}))?\.parquet$", re.IGNORECASE)


class ErroDeRede(Exception):
    """A fonte não respondeu depois de todas as tentativas."""


@dataclass(frozen=True)
class ArquivoFonte:
    nome: str
    url: str
    inicio: datetime
    fim: datetime  # exclusivo

    @property
    def anual(self) -> bool:
        return self.fim.year == self.inicio.year + 1 and self.inicio.month == 1 and self.fim.month == 1


def obter(url: str, tentativas: int = 3, espera: float = 15.0) -> bytes:
    ultimo: Exception | None = None
    for tentativa in range(tentativas):
        try:
            pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
            with urllib.request.urlopen(pedido, timeout=180) as resposta:
                return resposta.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as erro:
            ultimo = erro
            if tentativa + 1 < tentativas:
                time.sleep(espera * (tentativa + 1))
    raise ErroDeRede(f"{url}: {ultimo}")


def periodo(nome: str) -> tuple[datetime, datetime] | None:
    achado = _PERIODO.search(nome)
    if not achado:
        return None
    ano = int(achado.group(1))
    if achado.group(2):
        mes = int(achado.group(2))
        fim = datetime(ano + 1, 1, 1) if mes == 12 else datetime(ano, mes + 1, 1)
        return datetime(ano, mes, 1), fim
    return datetime(ano, 1, 1), datetime(ano + 1, 1, 1)


def arquivos_do_catalogo(recursos: list[dict]) -> list[ArquivoFonte]:
    """Arquivos Parquet do conjunto, um por período.

    Quando um ano tem arquivos mensais, o arquivo anual do mesmo ano (se houver)
    é ignorado, para não contar o mesmo período duas vezes.
    """
    arquivos = []
    for recurso in recursos:
        url = recurso.get("url", "")
        if str(recurso.get("format", "")).upper() != "PARQUET":
            continue
        nome = url.rsplit("/", 1)[-1]
        datas = periodo(nome)
        if datas:
            arquivos.append(ArquivoFonte(nome, url, *datas))
    anos_mensais = {a.inicio.year for a in arquivos if not a.anual}
    escolhidos = [a for a in arquivos if not (a.anual and a.inicio.year in anos_mensais)]
    return sorted({a.nome: a for a in escolhidos}.values(), key=lambda a: a.inicio)


def listar(conjunto: Conjunto) -> list[ArquivoFonte]:
    resposta = json.loads(obter(CATALOGO.format(id=conjunto.id)))
    if not resposta.get("success"):
        raise ErroDeRede(f"catálogo do ONS sem sucesso para {conjunto.id}")
    return arquivos_do_catalogo(resposta["result"]["resources"])
