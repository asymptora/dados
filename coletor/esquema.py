"""Validação de esquema dos arquivos da fonte.

Um arquivo passa só quando todas as colunas declaradas existem com um tipo
aceito, todos os valores se leem, as colunas codificadas trazem códigos
conhecidos, nenhuma linha se repete e nenhuma data sai do período do arquivo. O
primeiro problema levanta ErroDeEsquema, e a coleta não grava nada do conjunto.

Um valor estranho, mas possível, não bloqueia: é publicado como veio e marcado
(ver qualidade.py).
"""

from __future__ import annotations

import math
from datetime import date, datetime

import pyarrow as pa

from .fontes import DATA, INSTANTE, INTEIRO, NUMERO, TEXTO, Conjunto


class ErroDeEsquema(Exception):
    """Um arquivo da fonte não corresponde ao esquema declarado."""


def _texto_arrow(tipo: pa.DataType) -> bool:
    return pa.types.is_string(tipo) or pa.types.is_large_string(tipo)


def _aceita(logico: str, tipo: pa.DataType) -> bool:
    if logico == TEXTO:
        return _texto_arrow(tipo) or pa.types.is_null(tipo)
    if logico == NUMERO:
        return (
            pa.types.is_floating(tipo)
            or pa.types.is_integer(tipo)
            or pa.types.is_decimal(tipo)
            or _texto_arrow(tipo)
            or pa.types.is_null(tipo)
        )
    if logico == INTEIRO:
        return pa.types.is_integer(tipo) or pa.types.is_floating(tipo) or pa.types.is_null(tipo)
    if logico in (INSTANTE, DATA):
        return pa.types.is_timestamp(tipo) or pa.types.is_date(tipo) or _texto_arrow(tipo)
    raise ValueError(f"tipo lógico desconhecido: {logico}")


def ler_numero(valor: object) -> float | None:
    if valor is None:
        return None
    if not isinstance(valor, (int, float)):
        valor = str(valor).strip()
        if valor == "":
            return None
        # Alguns arquivos do ONS usam vírgula decimal.
        if "," in valor and "." not in valor:
            valor = valor.replace(",", ".")
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError(f"não é um número finito: {valor!r}")
    return numero


def ler_instante(valor: object) -> datetime:
    if isinstance(valor, datetime):
        return valor.replace(tzinfo=None)
    if isinstance(valor, date):
        return datetime(valor.year, valor.month, valor.day)
    texto = str(valor).strip().replace("T", " ")
    for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, formato)
        except ValueError:
            continue
    raise ValueError(f"não é data e hora: {valor!r}")


def ler_data(valor: object) -> date:
    return ler_instante(valor).date()


def ler_texto(valor: object) -> str:
    return "" if valor is None else str(valor).strip()


def ler_inteiro(valor: object) -> int | None:
    return None if valor is None else int(valor)


_LEITORES = {
    TEXTO: ler_texto,
    NUMERO: ler_numero,
    INTEIRO: ler_inteiro,
    INSTANTE: ler_instante,
    DATA: ler_data,
}


def validar(conjunto: Conjunto, tabela: pa.Table, origem: str, inicio: date | None = None, fim: date | None = None) -> list[dict]:
    """Devolve as linhas das colunas declaradas, já lidas; senão, levanta ErroDeEsquema.

    `inicio` é o primeiro dia coberto pelo arquivo: decide se uma coluna de
    `opcionais_ate` pode faltar. Com `fim` (exclusivo), toda linha precisa estar
    no período do arquivo.
    """
    nomes = set(tabela.column_names)
    vazias = {
        c
        for c, desde in conjunto.opcionais_ate.items()
        if c not in nomes and inicio is not None and inicio < desde
    }
    ausentes = [c for c in conjunto.colunas if c not in nomes and c not in vazias]
    if ausentes:
        raise ErroDeEsquema(f"{origem}: colunas ausentes {ausentes}; encontradas {sorted(nomes)}")
    presentes = [c for c in conjunto.colunas if c not in vazias]
    for coluna in presentes:
        logico = conjunto.colunas[coluna]
        tipo = tabela.schema.field(coluna).type
        if not _aceita(logico, tipo):
            raise ErroDeEsquema(f"{origem}: a coluna {coluna} tem tipo {tipo}; esperado: {logico}")
    if tabela.num_rows == 0:
        raise ErroDeEsquema(f"{origem}: arquivo sem linhas")

    linhas: list[dict] = []
    vistas: set[tuple] = set()
    for indice, bruta in enumerate(tabela.select(presentes).to_pylist()):
        linha = dict.fromkeys(vazias)
        for coluna in presentes:
            logico = conjunto.colunas[coluna]
            try:
                linha[coluna] = _LEITORES[logico](bruta[coluna])
            except (TypeError, ValueError) as erro:
                raise ErroDeEsquema(f"{origem}: linha {indice}, coluna {coluna}: {erro}") from None
        for coluna, permitidos in conjunto.codigos.items():
            if linha[coluna] not in permitidos:
                raise ErroDeEsquema(
                    f"{origem}: linha {indice}, coluna {coluna} com código desconhecido {linha[coluna]!r}"
                )
        momento = linha[conjunto.coluna_tempo]
        dia = momento.date() if isinstance(momento, datetime) else momento
        if inicio and fim and not inicio <= dia < fim:
            raise ErroDeEsquema(f"{origem}: linha {indice} de {dia.isoformat()}, fora do período do arquivo")
        chave = tuple(linha[c] for c in conjunto.chave)
        if chave and chave in vistas:
            raise ErroDeEsquema(f"{origem}: linha {indice} repetida: {', '.join(map(str, chave))}")
        vistas.add(chave)
        linhas.append(linha)
    return linhas
