"""Indicadores de hidrologia: energia armazenada e energia natural afluente, do ONS.

O armazenamento vem em % da energia armazenável máxima de cada submercado. O do SIN
é calculado: a soma da energia dos quatro sobre a soma da capacidade dos quatro, e
não a média dos percentuais.

A comparação é com a mesma data dos dez anos anteriores. A faixa diz onde o dia fica
entre esses dez valores; não é intervalo de previsão. Um dia que a coleta marcou como
suspeito aparece como o ONS publicou, e entra trocado na faixa (suspeitos.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from indicadores import estatistica, leitura, pagina, suspeitos
from indicadores.pagina import grafico, indicador, linha, serie

SUBMERCADOS = ("SE", "S", "NE", "N")
SIN = "SIN"
AREAS = (SIN, *SUBMERCADOS)
NOMES = {SIN: (SIN, "sin"), **pagina.SUBMERCADOS}
#: Dias da média da afluência, e quantos precisam ter valor.
JANELA, MINIMO = 30, 15


@dataclass(frozen=True)
class Series:
    """Uma coluna por área, um dia por linha. O dia que falta na fonte fica vazio."""

    armazenamento: pd.DataFrame  # % da capacidade, como o ONS publica
    comparavel: pd.DataFrame  # o mesmo, sem os dias suspeitos: é o que forma a faixa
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


def comparavel(ear: pd.DataFrame, percentual: pd.DataFrame, capacidade: pd.DataFrame) -> pd.DataFrame:
    """O armazenamento com o dia suspeito trocado; o SIN é refeito só nesses dias."""
    subs = list(SUBMERCADOS)
    marcas = suspeitos.marcados(ear, "data", "subsistema", percentual[subs])
    trocado = suspeitos.nivel(percentual[subs], marcas)
    sin = (trocado * capacidade[subs]).sum(axis=1, skipna=False) / capacidade[SIN]
    return percentual.assign(**trocado, **{SIN: percentual[SIN].where(~marcas.any(axis=1), sin)})


def carregar(raiz: Path = leitura.RAIZ, desde: int | None = None) -> Series:
    ear = leitura.ler("ons/ear-diario", desde=desde, raiz=raiz)
    percentual, capacidade = armazenamento(ear)
    ena = leitura.ler("ons/ena-diario", desde=desde, raiz=raiz)
    da_mlt, energia = _por_dia(ena, "ena_bruta_percentual_mlt"), _por_dia(ena, "ena_bruta_mwmed")
    marcas = suspeitos.marcados(ena, "data", "subsistema", energia)
    coerente, mlt = suspeitos.afluencia(energia, da_mlt, media_de_longo_termo(energia, da_mlt), marcas)
    return Series(percentual, comparavel(ear, percentual, capacidade), capacidade, da_mlt, coerente, mlt)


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


def na_data(serie: pd.Series, dia: date, anteriores: pd.Series | None = None) -> NaData:
    """`anteriores` é a série dos anos comparados; sem ela, a própria."""
    amostra = estatistica.na_mesma_data(serie if anteriores is None else anteriores, dia)
    valor = valor_no_dia(serie, dia)
    return NaData(valor, (dia.year - estatistica.ANOS_DA_FAIXA, dia.year - 1), estatistica.faixa(amostra), estatistica.posicao(valor, amostra))


def contra_a_faixa(serie: pd.Series, dia: date, dias: int = 365, anteriores: pd.Series | None = None) -> pd.DataFrame:
    """O valor de cada dia e a faixa da data dele. Cada dia usa os dez anos anteriores ao seu."""
    eixo = pd.date_range(end=pd.Timestamp(dia), periods=dias, freq="D")
    linhas = []
    for d in eixo:
        n = na_data(serie, d.date(), anteriores)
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
    return f"A capacidade de armazenamento ({NOMES[area][0]}) mudou entre os anos comparados: {'; '.join(partes)}."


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


# ---------------------------------------------------------------- a página

CONJUNTOS = ("cmo-semi-horario", "ear-diario-por-subsistema", "ena-diario-por-subsistema")


def _indicadores(s: Series, dia: date) -> dict:
    sin = s.armazenamento[SIN]
    amostra = estatistica.na_mesma_data(s.comparavel[SIN], dia)
    de, ate = dia.year - estatistica.ANOS_DA_FAIXA, dia.year - 1
    comparacao = f"mesma data, {de} a {ate}"
    aviso = aviso_de_capacidade(SIN, mudancas_de_capacidade(s.capacidade[SIN], dia))
    valor = valor_no_dia(sin, dia)
    faixa = pagina.referencia(comparacao, valor, amostra, aviso)
    datas = {"inicio": str(estatistica.mesma_data(dia, de)), "fim": str(estatistica.mesma_data(dia, ate))}
    blocos = {
        "armazenamento_sin": indicador(valor, "%", pagina.periodo(dia), "calculado", "ONS", "energia-armazenada", recorte=SIN, referencia=faixa),
        "mediana_da_data": indicador(faixa["mediana"], "%", datas, "calculado", "ONS", "energia-armazenada", recorte=f"{SIN}, {comparacao}"),
    }
    for sub, nome in (("SE", "afluencia_se_co"), ("NE", "afluencia_ne")):
        blocos[nome] = indicador(valor_no_dia(afluencia_movel(s.energia_afluente[sub], s.mlt[sub]), dia), "% da MLT", pagina.periodo(dia, JANELA), "calculado", "ONS", "energia-natural-afluente", recorte=NOMES[sub][0])
    return blocos


def _graficos(s: Series, cmo: dict[str, pd.Series], dia: date) -> dict:
    ano = pagina.periodo(dia, 365)
    dias = pd.date_range(end=pd.Timestamp(dia), periods=365, freq="D")
    eixo = [str(d.date()) for d in dias]
    mlt = [linha("mlt", "média de longo termo", 100)]
    movel = {sub: afluencia_movel(s.energia_afluente[sub], s.mlt[sub]) for sub in SUBMERCADOS}
    g = {}
    for area, (nome, final) in NOMES.items():
        faixa = contra_a_faixa(s.armazenamento[area], dia, anteriores=s.comparavel[area])
        g[f"armazenamento-{final}"] = grafico("% da energia máxima", ano, "calculado" if area == SIN else "publicado", "ONS", "energia-armazenada", eixo, [
            serie("atual", "energia armazenada", faixa["atual"]),
            serie("minimo", "mínima da data em dez anos", faixa["minimo"]),
            serie("mediana", "mediana da data em dez anos", faixa["mediana"]),
            serie("maximo", "máxima da data em dez anos", faixa["maximo"]),
        ], recorte=nome)
    g["afluencia-30-dias"] = grafico("% da MLT", pagina.periodo(dia, JANELA), "calculado", "ONS", "energia-natural-afluente", [NOMES[sub][0] for sub in SUBMERCADOS], [
        serie("afluencia", "energia natural afluente bruta, soma de 30 dias", [valor_no_dia(movel[sub], dia) for sub in SUBMERCADOS]),
    ], linhas=mlt)
    desde_janeiro = {sub: no_ano(movel[sub], dia) for sub in ("SE", "NE")}
    g["afluencia-no-ano"] = grafico("% da MLT, soma móvel de 30 dias", {"inicio": f"{dia.year}-01-01", "fim": str(dia)}, "calculado", "ONS", "energia-natural-afluente", [str(d.date()) for d in desde_janeiro["SE"].index], [
        serie("se_co", "SE/CO", desde_janeiro["SE"]), serie("ne", "NE", desde_janeiro["NE"]),
    ], linhas=mlt)
    for sub, (nome, final) in pagina.SUBMERCADOS.items():
        g[f"cmo-12-meses-{final}"] = grafico("R$/MWh", ano, "calculado", "ONS", "cmo-diario", eixo, [serie("cmo", "CMO médio do dia", cmo[sub].reindex(dias))], recorte=nome)
        g[f"afluencia-diaria-{final}"] = grafico("% da MLT", ano, "publicado", "ONS", "energia-natural-afluente", eixo, [serie("afluencia", "energia natural afluente bruta", s.afluencia[sub].reindex(dias))], recorte=nome, linhas=mlt)
    return g


def montar(ctx: pagina.Contexto) -> dict:
    """O arquivo do painel Hidrologia."""
    dia = ctx.dia_da_pagina(CONJUNTOS)
    # 365 dias, cada um contra os dez anos anteriores ao seu.
    s = carregar(ctx.raiz, desde=dia.year - estatistica.ANOS_DA_FAIXA - 1)
    horas = leitura.ler("ons/cmo-horario", desde=dia.year - 1, raiz=ctx.raiz)
    cmo = {sub: suspeitos.cmo(horas[horas.subsistema == sub])[1].mean(axis=1, skipna=False) for sub in SUBMERCADOS}
    return pagina.arquivo("hidrologia", ctx, dia, CONJUNTOS, _indicadores(s, dia), _graficos(s, cmo, dia))
