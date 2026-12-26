"""As contas comuns dos indicadores. Cada uma existe só aqui.

Valor que falta (None ou NaN) sai da conta e nunca vira zero. Sem valor nenhum, o
resultado é None. Nada é arredondado: isso é da página.
"""

from __future__ import annotations

import calendar
import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

#: Anos da faixa histórica: os dez anteriores ao do dia.
ANOS_DA_FAIXA = 10


def presentes(valores: Iterable) -> np.ndarray:
    """Os valores que existem, na ordem."""
    lista = np.array([math.nan if v is None or v is pd.NA else float(v) for v in valores], dtype=float)
    if np.isinf(lista).any():
        raise ValueError("há valor infinito")
    return lista[~np.isnan(lista)]


def media(valores: Iterable) -> float | None:
    v = presentes(valores)
    return float(v.mean()) if v.size else None


def quantil(valores: Iterable, q: float) -> float | None:
    """O valor no quantil q (0 a 1), por interpolação linear entre os vizinhos."""
    if not 0 <= q <= 1:
        raise ValueError(f"quantil fora de 0 a 1: {q}")
    v = presentes(valores)
    return float(np.quantile(v, q)) if v.size else None


def mediana(valores: Iterable) -> float | None:
    """O valor do meio; em amostra par, a média dos dois do meio."""
    return quantil(valores, 0.5)


def percentil(valor: float | None, amostra: Iterable) -> float | None:
    """Parcela da amostra com valor menor, em %. O empate não conta."""
    v = presentes(amostra)
    if not v.size or not presentes([valor]).size:
        return None
    return float(100 * (v < valor).mean())


@dataclass(frozen=True)
class Faixa:
    minimo: float
    mediana: float
    maximo: float
    amostra: int


def faixa(valores: Iterable) -> Faixa | None:
    """Mínimo, mediana e máximo. None quando falta mais da metade dos valores."""
    todos = list(valores)
    v = presentes(todos)
    if not v.size or 2 * v.size < len(todos):
        return None
    return Faixa(float(v.min()), mediana(v), float(v.max()), int(v.size))


def posicao(valor: float | None, amostra: Iterable) -> dict | None:
    """Onde o valor está na faixa da amostra: abaixo, dentro ou acima, e o percentil.

    Igual ao mínimo ou ao máximo é dentro. None sem valor ou sem faixa.
    """
    todos = list(amostra)
    f = faixa(todos)
    if f is None or not presentes([valor]).size:
        return None
    onde = "abaixo" if valor < f.minimo else "acima" if valor > f.maximo else "dentro"
    return {"situacao": onde, "percentil": percentil(valor, todos)}


def mesma_data(dia: date, ano: int) -> date:
    """O mesmo dia e mês em outro ano. 29/02, em ano sem esse dia, é 28/02."""
    if (dia.month, dia.day) == (2, 29) and not calendar.isleap(ano):
        return date(ano, 2, 28)
    return date(ano, dia.month, dia.day)


def na_mesma_data(serie: pd.Series, dia: date, anos: int = ANOS_DA_FAIXA) -> list[float | None]:
    """O valor da série na mesma data de cada um dos anos anteriores, do mais antigo
    ao mais novo; None onde falta. A série tem um valor por dia, com o dia no índice."""
    dias = [pd.Timestamp(mesma_data(dia, a)) for a in range(dia.year - anos, dia.year)]
    return [None if pd.isna(v) else float(v) for v in serie.reindex(dias)]


def janela_movel(serie: pd.Series, dias: int, minimo: int) -> pd.Series:
    """Média de cada janela de `dias` dias corridos, encerrada em cada dia.

    Dia que falta no meio conta no tamanho da janela, e não na média. Com menos de
    `minimo` valores, ou antes de a primeira janela se completar, o resultado é vazio.
    """
    if not 1 <= minimo <= dias:
        raise ValueError(f"mínimo de {minimo} valores numa janela de {dias} dias")
    if serie.empty:
        return serie.astype(float)
    completa = serie.astype(float).reindex(pd.date_range(serie.index.min(), serie.index.max(), freq="D"))
    movel = completa.rolling(dias, min_periods=minimo).mean()
    movel.iloc[: dias - 1] = math.nan
    return movel


def intervalo_da_media(serie: pd.Series, semanas: int, semente: int, nivel: float = 95, sorteios: int = 5000) -> tuple[float, float] | None:
    """Limites do intervalo da média, por sorteio de semanas inteiras com reposição.

    Dias vizinhos se parecem. Sortear dias soltos os trataria como independentes e
    daria um intervalo estreito demais. As semanas são blocos de sete dias contados
    do último dia do índice; o índice cobre a janela inteira, com vazio onde falta.
    """
    if len(serie) != 7 * semanas or not (serie.index[1:] - serie.index[:-1] == pd.Timedelta(days=1)).all():
        raise ValueError(f"a janela precisa ter {semanas} semanas de dias seguidos")
    blocos = serie.to_numpy(dtype=float).reshape(semanas, 7)
    contagem = (~np.isnan(blocos)).sum(axis=1)
    if not contagem.any():
        return None
    soma = np.nansum(blocos, axis=1)
    sorteio = np.random.default_rng(semente).integers(0, semanas, (sorteios, semanas))
    dias = contagem[sorteio].sum(axis=1)
    medias = soma[sorteio].sum(axis=1)[dias > 0] / dias[dias > 0]
    fora = (100 - nivel) / 2
    inferior, superior = np.percentile(medias, [fora, 100 - fora])
    return float(inferior), float(superior)
