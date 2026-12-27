"""Indicadores de hidrologia: energia armazenada e energia natural afluente, do ONS.

O armazenamento vem em % da energia armazenável máxima de cada submercado. O do SIN
é calculado: a soma da energia dos quatro sobre a soma da capacidade dos quatro, e
não a média dos percentuais.

A comparação é com a mesma data dos dez anos anteriores. A faixa diz onde o dia fica
entre esses dez valores; não é intervalo de previsão.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from indicadores import estatistica, leitura

SUBMERCADOS = ("SE", "S", "NE", "N")
SIN = "SIN"
AREAS = (SIN, *SUBMERCADOS)
NOMES = {"SIN": "SIN", "SE": "SE/CO", "S": "S", "NE": "NE", "N": "N"}
#: Dias da média da afluência, e quantos precisam ter valor.
JANELA, MINIMO = 30, 15


@dataclass(frozen=True)
class Series:
    """Uma coluna por área, um dia por linha. O dia que falta na fonte fica vazio."""

    armazenamento: pd.DataFrame  # % da capacidade
    capacidade: pd.DataFrame  # MWmês
    # Afluência bruta, só dos submercados: % da média de longo termo (MLT), energia e MLT.
    afluencia: pd.DataFrame  # % da MLT, como o ONS publica
    energia_afluente: pd.DataFrame  # MWmed
    mlt: pd.DataFrame  # MWmed


def _por_dia(tabela: pd.DataFrame, coluna: str) -> pd.DataFrame:
    dias = tabela.pivot(index="data", columns="subsistema", values=coluna).reindex(columns=SUBMERCADOS)
    return dias.reindex(pd.date_range(dias.index.min(), dias.index.max(), freq="D")).astype(float)


def armazenamento(ear: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Percentual e capacidade de cada área. O SIN só existe com os quatro submercados."""
    percentual, energia, capacidade = (_por_dia(ear, c) for c in ("ear_percentual", "ear_mwmes", "ear_max_mwmes"))
    capacidade[SIN] = capacidade[list(SUBMERCADOS)].sum(axis=1, skipna=False)
    percentual[SIN] = 100 * energia.sum(axis=1, skipna=False) / capacidade[SIN]
    return percentual[list(AREAS)], capacidade[list(AREAS)]


def carregar(raiz: Path = leitura.RAIZ, desde: int | None = None) -> Series:
    percentual, capacidade = armazenamento(leitura.ler("ons/ear-diario", desde=desde, raiz=raiz))
    ena = leitura.ler("ons/ena-diario", desde=desde, raiz=raiz)
    da_mlt, energia = _por_dia(ena, "ena_bruta_percentual_mlt"), _por_dia(ena, "ena_bruta_mwmed")
    return Series(percentual, capacidade, da_mlt, energia, media_de_longo_termo(energia, da_mlt))


# ---------------------------------------------------------------- armazenamento


def valor_no_dia(serie: pd.Series, dia: date) -> float | None:
    v = serie.get(pd.Timestamp(dia))
    return None if v is None or pd.isna(v) else float(v)


@dataclass(frozen=True)
class NaData:
    """O valor do dia e a mesma data nos dez anos anteriores."""

    valor: float | None
    anos: tuple[int, int]
    faixa: estatistica.Faixa | None
    posicao: dict | None


def na_data(serie: pd.Series, dia: date) -> NaData:
    amostra = estatistica.na_mesma_data(serie, dia)
    valor = valor_no_dia(serie, dia)
    return NaData(valor, (dia.year - estatistica.ANOS_DA_FAIXA, dia.year - 1), estatistica.faixa(amostra), estatistica.posicao(valor, amostra))


def contra_a_faixa(serie: pd.Series, dia: date, dias: int = 365) -> pd.DataFrame:
    """O valor de cada dia e a faixa da data dele. Cada dia usa os dez anos anteriores ao seu."""
    eixo = pd.date_range(end=pd.Timestamp(dia), periods=dias, freq="D")
    linhas = []
    for d in eixo:
        n = na_data(serie, d.date())
        f = n.faixa
        linhas.append({"atual": n.valor, "minimo": f and f.minimo, "mediana": f and f.mediana, "maximo": f and f.maximo})
    return pd.DataFrame(linhas, index=eixo, columns=["atual", "minimo", "mediana", "maximo"], dtype=float)


# ---------------------------------------------------------------- capacidade


@dataclass(frozen=True)
class MudancaDeCapacidade:
    dia: date
    antes: float
    depois: float


def mudancas_de_capacidade(capacidade: pd.Series, dia: date) -> list[MudancaDeCapacidade]:
    """Cada mudança da capacidade publicada entre a primeira data comparada e o dia.

    O percentual de anos com capacidades diferentes não tem a mesma base. Não há
    limite mínimo: toda mudança publicada entra.
    """
    inicio = estatistica.mesma_data(dia, dia.year - estatistica.ANOS_DA_FAIXA)
    # A soma dos quatro submercados tem erro de arredondamento binário; a fonte, não.
    c = capacidade.loc[pd.Timestamp(inicio) : pd.Timestamp(dia)].dropna().round(6)
    return [MudancaDeCapacidade(d.date(), float(a), float(b)) for d, a, b in zip(c.index[1:], c.iloc[:-1], c.iloc[1:]) if a != b]


def aviso_de_capacidade(area: str, mudancas: list[MudancaDeCapacidade]) -> str | None:
    """A frase que acompanha a faixa. None sem mudança."""
    if not mudancas:
        return None

    def numero(v: float, casas: int, sinal: str = "") -> str:
        return f"{v:{sinal},.{casas}f}".translate(str.maketrans(",.", ".,"))

    partes = [f"em {m.dia:%d/%m/%Y}, de {numero(m.antes, 0)} para {numero(m.depois, 0)} MWmês ({numero(100 * (m.depois / m.antes - 1), 1, '+')}%)" for m in mudancas]
    return f"A capacidade de armazenamento ({NOMES[area]}) mudou entre os anos comparados: {'; '.join(partes)}."


# ---------------------------------------------------------------- afluência


def media_de_longo_termo(energia: pd.DataFrame, percentual: pd.DataFrame) -> pd.DataFrame:
    """A MLT de cada dia, em MWmed, tirada da própria série: energia sobre percentual.

    O ONS publica a afluência em MWmed e em % da MLT, e não a MLT. Com percentual
    zero não há como tirá-la, e o dia fica vazio.
    """
    return 100 * energia / percentual.where(percentual > 0)


def afluencia_movel(energia: pd.Series, mlt: pd.Series) -> pd.Series:
    """Afluência de 30 dias, em % da média de longo termo (MLT) do período, em cada dia.

    É a energia somada nos 30 dias sobre a MLT somada nos mesmos dias. A MLT muda de
    mês para mês: a média dos percentuais diários daria peso demais ao mês de MLT
    menor quando a janela pega dois meses. Com menos de 15 dias com valor, fica vazia.
    """
    existe = energia.notna() & mlt.notna()
    # As duas médias têm os mesmos dias: a razão entre elas é a razão entre as somas.
    return 100 * estatistica.janela_movel(energia.where(existe), JANELA, MINIMO) / estatistica.janela_movel(mlt.where(existe), JANELA, MINIMO)


def no_ano(serie: pd.Series, dia: date) -> pd.Series:
    """Os dias de 1º de janeiro até o dia."""
    return serie.reindex(pd.date_range(date(dia.year, 1, 1), dia, freq="D"))
