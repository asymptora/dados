"""O que entra na conta no lugar de um valor que a coleta marcou como suspeito.

A coleta marca (coletor/qualidade.py) e aqui não há limite nenhum. O valor da fonte
continua na série e nos gráficos que mostram o publicado; a troca vale só para média,
faixa, desvio e ponderação. As alternativas comparadas estão em
docs/notas/valores-suspeitos.md.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from indicadores.leitura import QUALIDADE, grade

SUSPEITO = "suspeito"


def _mediana_ao_redor(tabela: pd.DataFrame, dias: int) -> pd.DataFrame:
    """A mediana, coluna a coluna, dos dias de antes e de depois, sem o próprio dia."""
    vizinhos = np.stack([tabela.shift(k).to_numpy(dtype=float) for k in range(-dias, dias + 1) if k])
    cheias = ~np.isnan(vizinhos).all(axis=0)
    saida = np.full(tabela.shape, np.nan)
    saida[cheias] = np.nanmedian(vizinhos[:, cheias], axis=0)
    return pd.DataFrame(saida, index=tabela.index, columns=tabela.columns)


def marcados(tabela: pd.DataFrame, linhas: str, colunas: str, como: pd.DataFrame) -> pd.DataFrame:
    """Onde há valor suspeito, no formato de `como` (dia por hora, ou dia por submercado)."""
    suspeitas = tabela[tabela[QUALIDADE] == SUSPEITO]
    marcas = pd.DataFrame(False, index=como.index, columns=como.columns)
    for dia, coluna in zip(suspeitas[linhas], suspeitas[colunas]):
        marcas.loc[dia, coluna] = True
    return marcas


def preco(por_hora: pd.DataFrame, marcas: pd.DataFrame) -> pd.DataFrame:
    """A hora suspeita vira a média da hora boa de antes e da de depois, no mesmo dia."""
    if not marcas.to_numpy().any():
        return por_hora
    bons = por_hora.mask(marcas)
    antes, depois = bons.ffill(axis=1), bons.bfill(axis=1)
    return por_hora.where(~marcas, (antes.fillna(depois) + depois.fillna(antes)) / 2)


def cmo(tabela: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """O CMO de um submercado, dia por hora: o publicado e o das contas."""
    publicado = grade(tabela, "cmo_rs_mwh")
    return publicado, preco(publicado, marcados(tabela, "dia", "hora", publicado))


def geracao(por_hora: pd.DataFrame, marcas: pd.DataFrame, dias: int = 3) -> pd.DataFrame:
    """A hora suspeita vira a mediana da mesma hora nos dias vizinhos."""
    if not marcas.to_numpy().any():
        return por_hora
    return por_hora.where(~marcas, _mediana_ao_redor(por_hora.mask(marcas), dias))


def nivel(diario: pd.DataFrame, marcas: pd.DataFrame, dias: int = 7) -> pd.DataFrame:
    """O reservatório do dia suspeito vira a mediana dos dias vizinhos."""
    if not marcas.to_numpy().any():
        return diario
    return diario.where(~marcas, _mediana_ao_redor(diario.mask(marcas), dias))


def afluencia(energia: pd.DataFrame, percentual: pd.DataFrame, mlt: pd.DataFrame, marcas: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Energia e MLT do dia suspeito, pela coluna que combina com os dias vizinhos.

    A MLT vem dos vizinhos. A energia é a publicada ou a refeita pelo percentual, a mais
    perto, em razão, dos vizinhos. Se as duas concordam entre si, as duas estão erradas,
    e vale a mediana dos vizinhos.
    """
    if not marcas.to_numpy().any():
        return energia, mlt
    mlt_boa = _mediana_ao_redor(mlt.mask(marcas), 2)
    vizinha = _mediana_ao_redor(energia.mask(marcas), 3)
    pelo_percentual = percentual * mlt_boa / 100

    def distancia(v: pd.DataFrame) -> pd.DataFrame:
        return np.log(v.where(v > 0) / vizinha).abs().fillna(np.inf)

    escolhida = energia.where(distancia(energia) <= distancia(pelo_percentual), pelo_percentual)
    concordam = (energia - pelo_percentual).abs() <= 0.01 * energia.abs()
    escolhida = escolhida.where(~concordam, vizinha)
    return energia.where(~marcas, escolhida), mlt.where(~marcas, mlt_boa)
