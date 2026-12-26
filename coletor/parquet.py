"""O Parquet anual de cada série do ONS, anexo da versão fixa series-parquet.

Sai das mesmas linhas dos CSV mensais, com a licença, a atribuição e o método
nos metadados. Fica fora do git: cada coleta trocava o arquivo do ano inteiro, e
o repositório crescia sem que houvesse dado novo na mesma proporção. O workflow
gera todos em .bruto/ e envia só os que mudaram (.github/scripts/parquet.sh).
"""

from __future__ import annotations

from datetime import timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from . import saida
from .fontes import NOTA_REVISAO
from .series import DATA, FUSO, INSTANTE, INTEIRO, NOTA_QUALIDADE, NUMERO, SERIES, TEXTO, Serie

BRASILIA = timezone(timedelta(hours=-3))  # sem horário de verão desde 2019


def tabela(serie: Serie, linhas: list[dict]) -> pa.Table:
    tipos_arrow = {
        INSTANTE: pa.timestamp("s", tz="-03:00"),
        DATA: pa.date32(),
        NUMERO: pa.float64(),
        INTEIRO: pa.int64(),
        TEXTO: pa.string(),
    }
    ordenadas = saida.ordenar(serie, linhas)
    colunas = {}
    for c in serie.colunas:
        valores = [l.get(c.nome) for l in ordenadas]
        if c.tipo == INSTANTE:
            valores = [None if v is None else v.replace(tzinfo=BRASILIA) for v in valores]
        if c.tipo == NUMERO:
            valores = [None if v is None else round(v, c.casas) for v in valores]
        colunas[c.nome] = pa.array(valores, type=tipos_arrow[c.tipo])
    metadados = {
        "titulo": serie.titulo,
        "licenca": serie.licenca,
        "atribuicao": serie.atribuicao,
        "metodo": " ".join(serie.metodo),
        "qualidade": NOTA_QUALIDADE,
        "nota_revisao": NOTA_REVISAO,
        "manifesto": "; ".join(f"manifesto/ons/{c}.json" for c in serie.conjuntos),
        "horario": FUSO,
    }
    return pa.table(colunas).replace_schema_metadata({k: v.encode("utf-8") for k, v in metadados.items()})


def gerar(raiz: Path, destino: Path) -> list[Path]:
    """Grava em destino um arquivo por série e ano, <serie>-<AAAA>.parquet."""
    destino.mkdir(parents=True, exist_ok=True)
    gerados = []
    for serie in SERIES:
        for ano in saida.anos_gravados(raiz / serie.pasta):
            arquivo = destino / f"{serie.slug}-{ano}.parquet"
            pq.write_table(tabela(serie, saida.ler(raiz, serie, ano)), arquivo, compression="zstd")
            gerados.append(arquivo)
    return gerados
