"""Divide os CSV anuais em mensais, e confere uns contra os outros.

Serve à troca de formato de dezembro de 2026: sai daqui junto com o último CSV
anual. A conferência compara o texto das linhas, uma a uma, na ordem, sem a
coluna `qualidade`, que só existe nos mensais.
"""

from __future__ import annotations

import csv
from itertools import zip_longest
from pathlib import Path
from typing import Iterator

from . import ccee, qualidade, saida
from .series import SERIES

PASTAS = (*(s.pasta for s in SERIES), str(ccee.PASTA))


def _anuais(raiz: Path, pasta: str) -> list[Path]:
    return sorted((raiz / pasta).glob("[0-9][0-9][0-9][0-9].csv"))


def _linhas(arquivo: Path) -> Iterator[list[str]]:
    """O cabeçalho das colunas e as linhas, sem os comentários e sem a qualidade."""
    with arquivo.open(encoding="utf-8", newline="") as texto:
        leitor = csv.reader(l for l in texto if not l.startswith("#"))
        colunas = next(leitor)
        fim = -1 if colunas[-1] == "qualidade" else None
        yield colunas[:fim]
        for linha in leitor:
            yield linha[:fim]


def dividir(raiz: Path) -> int:
    """Grava os mensais a partir dos anuais, com a qualidade marcada; devolve quantos."""
    anos: set[int] = set()
    for serie in SERIES:
        for anual in _anuais(raiz, serie.pasta):
            saida.gravar(raiz, serie, int(anual.stem), saida.ler_arquivo(serie, anual))
            anos.add(int(anual.stem))
    for anual in _anuais(raiz, str(ccee.PASTA)):
        ccee.gravar(raiz, int(anual.stem), list(_linhas(anual))[1:])
    qualidade.marcar_series(raiz, anos)
    return sum(len(saida.arquivos(raiz / p, a)) for p in PASTAS for a in saida.anos_gravados(raiz / p))


def conferir(raiz: Path) -> tuple[int, list[str]]:
    """Quantas linhas anuais foram conferidas, e as diferenças."""
    total, diferencas = 0, []
    for pasta in PASTAS:
        anuais = _anuais(raiz, pasta)
        if {int(p.stem) for p in anuais} != set(saida.anos_gravados(raiz / pasta)):
            diferencas.append(f"{pasta}: os anos dos anuais e dos mensais não são os mesmos")
            continue
        for anual in anuais:
            mensais = saida.arquivos(raiz / pasta, int(anual.stem))
            colunas = {tuple(next(_linhas(m))) for m in mensais}
            esperadas = _linhas(anual)
            if colunas != {tuple(next(esperadas))}:
                diferencas.append(f"{anual.relative_to(raiz)}: colunas diferentes")
                continue
            juntas = (l for m in mensais for l in list(_linhas(m))[1:])
            for n, (a, b) in enumerate(zip_longest(esperadas, juntas), start=1):
                if a != b:
                    diferencas.append(f"{anual.relative_to(raiz)}, linha {n}: {a} no anual, {b} no mensal")
                    break
                total += 1
            for m in mensais:
                if any(linha[0][:7] != m.stem for linha in list(_linhas(m))[1:]):
                    diferencas.append(f"{m.relative_to(raiz)}: linha de outro mês")
    return total, diferencas
