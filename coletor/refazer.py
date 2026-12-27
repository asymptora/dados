"""Refaz as séries de um conjunto do ONS a partir dos originais guardados, sem ir à fonte.

Serve quando o cálculo muda e a fonte não: uma coluna nova, uma regra corrigida.
Os originais são os anexos da release que o manifesto aponta, baixados antes:

    gh release download dados-2026-12 --pattern 'RESTRICAO_COFF_*' --dir originais

Só as séries mudam; o manifesto continua dizendo de que arquivo elas saíram.
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

import pyarrow.parquet as pq

from . import baixar, manifesto, qualidade, saida
from . import fontes as f
from .coleta import PRODUTOS
from .esquema import ErroDeEsquema, validar


def refazer(raiz: Path, originais: Path, conjuntos: tuple[str, ...]) -> tuple[list[Path], list[str]]:
    """Regrava as séries; devolve os arquivos que mudaram e os originais com SHA-256 diferente do manifesto.

    Até o dados #39, a coleta regravava o arquivo ao guardar: o hash difere e os
    valores são os mesmos. Por isso a diferença é informada, e não recusada. O
    número de linhas precisa ser o do manifesto.
    """
    # A marca de qualidade entra depois dos valores: só no fim se sabe o que mudou.
    antes = {p: p.read_bytes() for p in (raiz / "series" / "ons").rglob("*.csv")}
    diferentes: list[str] = []
    anos: set[int] = set()
    for conjunto in (f.POR_ID[c] for c in conjuntos):
        arquivos = manifesto.carregar(raiz, conjunto)["arquivos"]
        if not arquivos:
            raise ValueError(f"{conjunto.id}: nenhum arquivo no manifesto")
        # Tudo é lido antes da primeira gravação: se falta um original, nada muda.
        partes: list[list[dict]] = [[] for _ in PRODUTOS[conjunto.id]]
        periodos = []
        for nome, entrada in arquivos.items():
            conteudo = (originais / entrada["anexo"]).read_bytes()
            if hashlib.sha256(conteudo).hexdigest() != entrada["sha256"]:
                diferentes.append(entrada["anexo"])
            inicio, fim = baixar.periodo(nome)
            linhas = validar(conjunto, pq.read_table(io.BytesIO(conteudo)), nome, inicio.date(), fim.date())
            if len(linhas) != entrada["linhas"]:
                raise ErroDeEsquema(f"{nome}: {len(linhas)} linhas; o manifesto diz {entrada['linhas']}")
            periodos.append((inicio, fim))
            for parte, (_, agregar, _) in zip(partes, PRODUTOS[conjunto.id]):
                parte += agregar(linhas)
        inicio, fim = min(p[0] for p in periodos), max(p[1] for p in periodos)
        anos.update(saida.anos(inicio, fim))
        for parte, (serie, _, escopo) in zip(partes, PRODUTOS[conjunto.id]):
            saida.substituir_periodo(raiz, serie, inicio, fim, parte, escopo)
    qualidade.marcar_series(raiz, anos)
    return sorted(p for p in (raiz / "series" / "ons").rglob("*.csv") if antes.get(p) != p.read_bytes()), diferentes
