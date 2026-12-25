"""Listagem e download dos arquivos do ONS.

Os arquivos ficam no bucket público do ONS (S3), sem conta. A listagem da
pasta de cada conjunto traz a data, o tamanho e o ETag de cada arquivo: é por
ela que a coleta percebe um arquivo trocado, de qualquer ano, sem baixar nada.
Se o bucket deixar de aceitar a listagem, os links vêm da página pública do
conjunto, sem ETag. Falhas de rede são tentadas de novo algumas vezes.
"""

from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from .fontes import Conjunto

# O robots.txt de dados.ons.org.br proíbe /api/ e pede 10 s entre pedidos: os
# links dos arquivos vêm da página pública de cada conjunto, e duas páginas
# nunca são pedidas com menos de 10 s de intervalo. Os arquivos ficam no S3 do
# ONS, outro servidor.
BUCKET = "https://ons-aws-prod-opendata.s3.amazonaws.com"
_S3 = "{http://s3.amazonaws.com/doc/2006-03-01/}"
PAGINA = "https://dados.ons.org.br/dataset/{id}"
INTERVALO = 10.0
_LINK = re.compile(r'href="(https?://[^"]+\.parquet)"', re.IGNORECASE)
_ultima_pagina: float | None = None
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
    # Da listagem do bucket; None quando o link veio da página pública.
    etag: str | None = None
    modificado: datetime | None = None
    tamanho: int | None = None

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


def um_por_periodo(arquivos: list[ArquivoFonte]) -> list[ArquivoFonte]:
    """Um arquivo por período, em ordem.

    Quando um ano tem arquivos mensais, o arquivo anual do mesmo ano (se houver)
    é ignorado, para não contar o mesmo período duas vezes.
    """
    anos_mensais = {a.inicio.year for a in arquivos if not a.anual}
    escolhidos = [a for a in arquivos if not (a.anual and a.inicio.year in anos_mensais)]
    return sorted({a.nome: a for a in escolhidos}.values(), key=lambda a: a.inicio)


def arquivos_do_catalogo(recursos: list[dict]) -> list[ArquivoFonte]:
    """Arquivos Parquet dos links da página do conjunto, um por período."""
    arquivos = []
    for recurso in recursos:
        url = recurso.get("url", "")
        if str(recurso.get("format", "")).upper() != "PARQUET":
            continue
        nome = url.rsplit("/", 1)[-1]
        datas = periodo(nome)
        if datas:
            arquivos.append(ArquivoFonte(nome, url, *datas))
    return um_por_periodo(arquivos)


def listar_bucket(conjunto: Conjunto, obter: Callable[[str], bytes] = obter) -> list[ArquivoFonte]:
    """Arquivos Parquet da pasta do conjunto no bucket, com ETag, data e tamanho."""
    prefixo = f"dataset/{conjunto.pasta}/"
    arquivos: list[ArquivoFonte] = []
    continuar: str | None = None
    while True:
        consulta = {"list-type": "2", "prefix": prefixo} | ({"continuation-token": continuar} if continuar else {})
        try:
            pagina = ET.fromstring(obter(f"{BUCKET}/?{urllib.parse.urlencode(consulta)}"))
        except ET.ParseError as erro:
            raise ErroDeRede(f"listagem do bucket do ONS ilegível para {conjunto.id}: {erro}") from erro
        for item in pagina.iter(f"{_S3}Contents"):
            chave = item.findtext(f"{_S3}Key", "")
            nome = chave.rsplit("/", 1)[-1]
            datas = periodo(nome)
            if not datas:
                continue
            arquivos.append(
                ArquivoFonte(
                    nome,
                    f"{BUCKET}/{urllib.parse.quote(chave)}",
                    *datas,
                    etag=item.findtext(f"{_S3}ETag", "").strip('"') or None,
                    modificado=datetime.fromisoformat(item.findtext(f"{_S3}LastModified", "").replace("Z", "+00:00")),
                    tamanho=int(item.findtext(f"{_S3}Size", "0")),
                )
            )
        continuar = pagina.findtext(f"{_S3}NextContinuationToken")
        if not continuar:
            break
    if not arquivos:
        raise ErroDeRede(f"bucket do ONS sem arquivos Parquet para {conjunto.id} em {prefixo}")
    return um_por_periodo(arquivos)


def links_da_pagina(pagina: str) -> list[dict]:
    """Recursos Parquet da página pública de um conjunto, no formato do catálogo."""
    return [{"url": html.unescape(u), "format": "PARQUET"} for u in dict.fromkeys(_LINK.findall(pagina))]


def listar(conjunto: Conjunto) -> list[ArquivoFonte]:
    """A listagem do bucket ou, se ela falhar, os links da página pública."""
    try:
        return listar_bucket(conjunto)
    except ErroDeRede:
        return listar_pagina(conjunto)


def listar_pagina(conjunto: Conjunto) -> list[ArquivoFonte]:
    global _ultima_pagina
    if _ultima_pagina is not None:
        falta = INTERVALO - (time.monotonic() - _ultima_pagina)
        if falta > 0:
            time.sleep(falta)
    try:
        pagina = obter(PAGINA.format(id=conjunto.id)).decode("utf-8", "replace")
    finally:
        _ultima_pagina = time.monotonic()
    recursos = links_da_pagina(pagina)
    if not recursos:
        raise ErroDeRede(f"página do ONS sem arquivos Parquet para {conjunto.id}")
    return arquivos_do_catalogo(recursos)
