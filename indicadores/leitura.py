"""Leitura das séries de series/, com a marca de qualidade de cada linha.

Uma série tem um arquivo por mês (AAAA/AAAA-MM.csv) ou por ano (AAAA.csv). Se os
dois existem no mesmo ano, vale o mensal, para nenhuma linha contar em dobro.

A coluna `qualidade` diz completo, parcial ou suspeito. O arquivo anual não tem
essa coluna: a marca vem vazia, e não "completo", porque ninguém conferiu ali.
Quem calcula não põe dia parcial em mínimo, máximo ou média sem dizer.

`instante` e `data` vêm como data e hora de Brasília, sem fuso: a fonte não usa
horário de verão, e todo instante do arquivo termina em -03:00. As séries por hora
ganham `dia` e `hora`.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
QUALIDADE = "qualidade"
FUSO = "-03:00"
HORAS = range(24)

_ANUAL = re.compile(r"\d{4}\.csv")
_MENSAL = re.compile(r"\d{4}-\d{2}\.csv")


def arquivos(raiz: Path, serie: str, desde: int | None = None, ate: int | None = None) -> list[Path]:
    """Os arquivos de uma série ("ons/cmo-horario") entre dois anos, do mais antigo ao mais novo."""
    pasta = raiz / "series" / serie
    if not pasta.is_dir():
        raise FileNotFoundError(f"não há a série {serie} em {raiz / 'series'}")
    por_ano: dict[int, list[Path]] = {int(p.stem): [p] for p in pasta.iterdir() if _ANUAL.fullmatch(p.name)}
    for ano in (p for p in pasta.iterdir() if p.is_dir() and re.fullmatch(r"\d{4}", p.name)):
        if meses := sorted(p for p in ano.iterdir() if _MENSAL.fullmatch(p.name) and p.name.startswith(ano.name)):
            por_ano[int(ano.name)] = meses
    return [p for ano in sorted(por_ano) if (desde is None or ano >= desde) and (ate is None or ano <= ate) for p in por_ano[ano]]


def _ler_arquivo(arquivo: Path) -> pd.DataFrame:
    # Só a célula vazia é falta de dado: "NA" ou "nan" escritos seriam texto.
    tabela = pd.read_csv(arquivo, comment="#", keep_default_na=False, na_values=[""], dtype={"instante": str, "data": str, "periodo": str, QUALIDADE: str}, low_memory=False)
    if QUALIDADE not in tabela:
        tabela[QUALIDADE] = pd.Series(pd.NA, index=tabela.index, dtype="str")
    return tabela


def ler(serie: str, desde: int | None = None, ate: int | None = None, raiz: Path = RAIZ) -> pd.DataFrame:
    """As linhas de uma série entre dois anos (os dois incluídos), na ordem dos arquivos."""
    lidos = arquivos(raiz, serie, desde, ate)
    if not lidos:
        raise FileNotFoundError(f"{serie}: nenhum arquivo entre {desde or 'o começo'} e {ate or 'o fim'}")
    tabela = pd.concat([_ler_arquivo(a) for a in lidos], ignore_index=True)
    if "instante" in tabela:
        texto = tabela["instante"]
        if not texto.str.endswith(FUSO).all():
            raise ValueError(f"{serie}: há instante sem o fuso {FUSO}")
        tabela["instante"] = pd.to_datetime(texto.str.removesuffix(FUSO), format="%Y-%m-%dT%H:%M")
        tabela["dia"] = tabela["instante"].dt.normalize()
        tabela["hora"] = tabela["instante"].dt.hour
    if "data" in tabela:
        tabela["data"] = pd.to_datetime(tabela["data"], format="%Y-%m-%d")
    return tabela


def grade(tabela: pd.DataFrame, coluna: str) -> pd.DataFrame:
    """Dia por hora, com todos os dias do primeiro ao último. A hora que falta fica vazia."""
    por_hora = tabela.pivot(index="dia", columns="hora", values=coluna).reindex(columns=HORAS).astype(float)
    return por_hora if por_hora.empty else por_hora.reindex(pd.date_range(por_hora.index.min(), por_hora.index.max(), freq="D"))


def dias_completos(por_hora: pd.DataFrame) -> pd.DataFrame:
    """A mesma grade, com o dia sem as 24 horas todo vazio."""
    return por_hora.where(por_hora.notna().all(axis=1))


def qualidade(raiz: Path = RAIZ, desde: int | None = None) -> pd.DataFrame:
    """As linhas de qualidade/AAAA.csv: tudo o que a conferência marcou, corrigido ou não."""
    arquivos = [p for p in sorted((raiz / "qualidade").glob("[0-9]*.csv")) if desde is None or int(p.stem) >= desde]
    if not arquivos:
        raise FileNotFoundError(f"não há tabela de qualidade em {raiz / 'qualidade'}")
    return pd.concat([pd.read_csv(p, comment="#", parse_dates=["data"]) for p in arquivos], ignore_index=True)


def faltas(raiz: Path = RAIZ, desde: int | None = None) -> pd.DataFrame:
    """O que a fonte deixou de publicar e ainda não corrigiu, de qualidade/AAAA.csv."""
    tabela = qualidade(raiz, desde)
    # "suspeito" é valor inesperado, e não falta: o dia tem todas as horas.
    return tabela[tabela.situacao.isin(["ausente", "parcial"]) & tabela.resolvido_em.isna()]
