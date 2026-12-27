"""Indicadores de operação e rede: carga, carga líquida, geração, cortes e intercâmbio, do ONS.

Carga líquida é a carga menos eólica, solar centralizada e MMGD. A MMGD é estimada
pelo ONS, e a carga líquida e a rampa herdam essa incerteza.

Corte é a energia não gerada por restrição de operação, nas usinas que o ONS apura. A
razão é a classificação do ONS: a energética é sobra de energia, e não limite de rede.

Valores em MWmed e MWh, como na fonte. Dia que a fonte publicou incompleto fica fora
das contas de carga e geração. Dia sem corte vale zero; mês sem arquivo fica vazio.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from indicadores import estatistica, leitura
from indicadores.leitura import HORAS, faltas, grade

SUBMERCADOS = ("SE", "S", "NE", "N")
SIN = "SIN"
FONTES = ("hidraulica", "termica", "nuclear", "eolica", "solar", "mmgd")
FONTES_CORTADAS = ("eolica", "solar")
#: REL, indisponibilidade externa; CNF, confiabilidade elétrica; ENE, razão energética; PAR, parecer de acesso.
RAZOES = ("REL", "CNF", "ENE", "PAR")

JANELA = 30
ANO = 365
#: Um trimestre de dias iguais da semana.
DIAS_IGUAIS = 13
#: A rampa da página, como no contrato em esquemas/.
HORAS_DA_RAMPA = 3
#: Segunda-feira é 0. O sábado não entra em nenhum dos dois.
TIPOS_DE_DIA = {"segunda a sexta": (0, 1, 2, 3, 4), "domingo": (6,)}
SEMANAS = 13
ANOS_COMPARADOS = 3
#: O intervalo da média, combinado em esquemas/: o mesmo dado dá sempre o mesmo resultado.
NIVEL, SORTEIOS, SEMENTE = 95, 5000, 1
#: Quantos dias para trás se procura um dia completo.
PROCURA = 7
#: Eficiência de ida e volta de uma bateria: NREL, Annual Technology Baseline 2024,
#: Utility-Scale Battery Storage, a partir de Cole e Karmakar (2023).
EFICIENCIA = 0.85
HORAS_DA_BATERIA = (2, 4)

_CONJUNTOS_DO_DIA = ("curva-carga", "geracao-usina-2")
_CONJUNTO_DO_CORTE = {"eolica": "restricao_coff_eolica_usi", "solar": "restricao_coff_fotovoltaica"}


@dataclass(frozen=True)
class Series:
    #: SIN, MWmed, dia por hora.
    carga: pd.DataFrame
    liquida: pd.DataFrame
    #: SIN, MWmed, por fonte.
    geracao: dict[str, pd.DataFrame]
    #: Dias com carga ou geração incompletas.
    incompletos: frozenset[pd.Timestamp]
    #: Uma linha por hora, submercado, fonte e razão, MWh.
    cortes: pd.DataFrame
    #: Uma linha por dia, usina e razão, MWh.
    usinas: pd.DataFrame
    #: Dias em que o corte de cada fonte é conhecido, com ou sem corte.
    apurados: dict[str, pd.DatetimeIndex]
    intercambio: pd.DataFrame
    #: R$/MWh, dia por hora, por submercado.
    cmo: dict[str, pd.DataFrame]


def coletado_ate(raiz: Path = leitura.RAIZ) -> dict[str, pd.Timestamp]:
    """O último dia que o arquivo de cortes de cada fonte cobre, com ou sem corte nele."""
    conjuntos = json.loads((raiz / "estado" / "coleta.json").read_text(encoding="utf-8"))["conjuntos"]
    return {f: pd.Timestamp(conjuntos[c]["cobre_ate"]) for f, c in _CONJUNTO_DO_CORTE.items()}


def dias_apurados(cortes: pd.DataFrame, falta: pd.DataFrame, ate: dict[str, pd.Timestamp]) -> dict[str, pd.DatetimeIndex]:
    """Do primeiro mês de cada fonte ao último dia coletado dela, menos os meses sem arquivo.

    O ONS apura a solar desde 04/2024. Antes disso não há dado, e zero seria falso. As
    duas fontes vêm em arquivos separados, e uma pode atrasar em relação à outra.
    """
    dias = {}
    for fonte in FONTES_CORTADAS:
        da_fonte = cortes.dia[cortes.fonte == fonte]
        if da_fonte.empty:
            dias[fonte] = pd.DatetimeIndex([])
            continue
        todos = pd.date_range(da_fonte.min().replace(day=1), ate[fonte], freq="D")
        meses = falta.data[falta.conjunto == _CONJUNTO_DO_CORTE[fonte]].dt.to_period("M")
        dias[fonte] = todos[~todos.to_period("M").isin(meses)]
    return dias


def carregar(raiz: Path = leitura.RAIZ, desde: int | None = None) -> Series:
    liquida = leitura.ler("ons/carga-liquida-horaria", desde=desde, raiz=raiz)
    liquida = liquida[liquida.subsistema == SIN]
    geracao = leitura.ler("ons/geracao-horaria", desde=desde, raiz=raiz)
    geracao = geracao.groupby(["fonte", "dia", "hora"], as_index=False).geracao_mwmed.sum(min_count=1)
    cortes = leitura.ler("ons/cortes-horario", desde=desde, raiz=raiz)
    cmo = leitura.ler("ons/cmo-horario", desde=desde, raiz=raiz)
    falta = faltas(raiz, desde)
    return Series(
        carga=grade(liquida, "carga_mwmed"),
        liquida=grade(liquida, "carga_liquida_mwmed"),
        geracao={f: grade(geracao[geracao.fonte == f], "geracao_mwmed") for f in FONTES},
        incompletos=frozenset(falta.data[falta.conjunto.isin(_CONJUNTOS_DO_DIA)]),
        cortes=cortes,
        usinas=leitura.ler("ons/cortes-usina-diario", desde=desde, raiz=raiz),
        apurados=dias_apurados(cortes, falta, coletado_ate(raiz)),
        intercambio=leitura.ler("ons/intercambio-horario", desde=desde, raiz=raiz),
        cmo={s: grade(cmo[cmo.subsistema == s], "cmo_rs_mwh") for s in SUBMERCADOS},
    )


def janela(dia: date, dias: int) -> pd.DatetimeIndex:
    """Os `dias` dias corridos encerrados em `dia`."""
    return pd.date_range(end=pd.Timestamp(dia), periods=dias, freq="D")


# ---------------------------------------------------------------- carga e carga líquida


def completo(series: Series, dia: date) -> bool:
    """As 24 horas de carga e de carga líquida, sem falta de carga nem de geração."""
    d = pd.Timestamp(dia)
    return d not in series.incompletos and all(d in g.index and g.loc[d].notna().all() for g in (series.carga, series.liquida))


def ultimo_dia_completo(series: Series, dia: date, procura: int = PROCURA) -> tuple[date, list[date]] | None:
    """O dia completo mais novo até `dia`, e os incompletos pulados, do mais novo ao mais antigo."""
    pulados = []
    for d in reversed(janela(dia, procura + 1)):
        if completo(series, d):
            return d.date(), pulados
        pulados.append(d.date())
    return None


def so_completos(series: Series, valores: pd.DataFrame, dias: pd.DatetimeIndex) -> pd.DataFrame:
    """As linhas dos dias pedidos, vazias nos dias incompletos."""
    return valores.reindex(dias).where(pd.Series([completo(series, d) for d in dias], index=dias, dtype=bool), axis=0)


def carga_liquida_dos_ultimos_dias(series: Series, dia: date, dias: int = 7) -> pd.DataFrame:
    return so_completos(series, series.liquida, janela(dia, dias))


def media_por_dia(series: Series, dia: date, dias: int = ANO) -> pd.DataFrame:
    """Carga e carga líquida médias de cada dia."""
    d = janela(dia, dias)
    return pd.DataFrame({nome: so_completos(series, g, d).mean(axis=1) for nome, g in (("carga", series.carga), ("carga_liquida", series.liquida))})


def rampas(liquida: pd.DataFrame, horas: int = 1) -> pd.DataFrame:
    """Carga líquida de cada hora menos a de `horas` antes, inclusive no dia anterior."""
    corrida = liquida.stack(future_stack=True)
    return corrida.diff(horas).unstack()


@dataclass(frozen=True)
class NaHora:
    valor: float
    hora: int


def _extremo(valores: pd.Series, qual: str) -> NaHora | None:
    """O maior ou o menor valor e a primeira hora dele. None sem valor nenhum."""
    v = valores.dropna()
    if v.empty:
        return None
    hora = v.idxmax() if qual == "maior" else v.idxmin()
    return NaHora(float(v[hora]), int(hora))


def menor_carga_liquida(series: Series, dia: date) -> NaHora | None:
    return _extremo(series.liquida.loc[pd.Timestamp(dia)], "menor") if completo(series, dia) else None


def maior_rampa(series: Series, dia: date, horas: int = 1) -> NaHora | None:
    """A maior subida da carga líquida em `horas` horas, e a hora em que ela termina.

    As primeiras horas do dia dependem do dia anterior; se ele falta, elas não entram.
    """
    if not completo(series, dia):
        return None
    dois_dias = series.liquida.reindex(janela(dia, 2))
    return _extremo(rampas(dois_dias, horas).loc[pd.Timestamp(dia)], "maior")


# ---------------------------------------------------------------- comparação com dias iguais da semana


def dias_iguais(dia: date, quantos: int = DIAS_IGUAIS) -> pd.DatetimeIndex:
    """Os `quantos` dias iguais da semana antes de `dia`, sem ele. Feriado conta como o dia que é."""
    return pd.date_range(end=pd.Timestamp(dia) - pd.Timedelta(days=7), periods=quantos, freq="7D")


@dataclass(frozen=True)
class FaixaPorHora:
    minimo: pd.Series
    maximo: pd.Series
    #: Dias completos na comparação.
    amostra: int


def faixa_por_hora(series: Series, dia: date) -> FaixaPorHora:
    """A menor e a maior carga líquida de cada hora nos dias iguais da semana, só com dias completos."""
    valores = so_completos(series, series.liquida, dias_iguais(dia)).dropna(how="all")
    return FaixaPorHora(valores.min(), valores.max(), len(valores))


def maiores_rampas(series: Series, dias: pd.DatetimeIndex, horas: int = HORAS_DA_RAMPA) -> pd.Series:
    """A maior rampa de cada dia, para comparar dias inteiros.

    Fica vazia no dia incompleto e no dia em que falta a véspera: sem ela, as primeiras
    horas não têm rampa, e a maior do dia pode ser outra.
    """
    corridos = pd.date_range(dias.min() - pd.Timedelta(days=1), dias.max(), freq="D")
    por_hora = rampas(series.liquida.reindex(corridos), horas).reindex(dias)
    return so_completos(series, por_hora, dias).max(axis=1, skipna=False)


def fins_por_ano(dia: date, anos: int = ANOS_COMPARADOS) -> list[tuple[int, pd.Timestamp]]:
    """O ano e o último dia da janela de cada um, do mais antigo ao mais novo.

    O passo é de 364 dias, 52 semanas, para cada janela ter os mesmos dias da semana. O
    ano é contado do dia da página: em 31/12, a janela anterior termina em 01/01.
    """
    return [(dia.year - a, pd.Timestamp(dia) - pd.Timedelta(days=364 * a)) for a in reversed(range(anos))]


def perfil(series: Series, fim: date, dias_da_semana: tuple[int, ...], semanas: int = SEMANAS) -> pd.Series:
    """A carga líquida média de cada hora, nos dias pedidos da semana, só com dias completos."""
    d = janela(fim, 7 * semanas)
    return so_completos(series, series.liquida, d[d.day_of_week.isin(dias_da_semana)]).mean()


def rampa_por_ano(series: Series, dia: date) -> pd.DataFrame:
    """A média da maior rampa de cada dia e o intervalo dela, por tipo de dia e ano, MWmed."""
    linhas = []
    for tipo, dias_da_semana in TIPOS_DE_DIA.items():
        for ano, fim in fins_por_ano(dia):
            d = janela(fim, 7 * SEMANAS)
            maiores = maiores_rampas(series, d).where(d.day_of_week.isin(dias_da_semana))
            inferior, superior = estatistica.intervalo_da_media(maiores, SEMANAS, SEMENTE, NIVEL, SORTEIOS) or (None, None)
            linhas.append((tipo, ano, estatistica.media(maiores), inferior, superior, int(maiores.notna().sum())))
    tabela = pd.DataFrame(linhas, columns=["tipo_de_dia", "ano", "media", "limite_inferior", "limite_superior", "dias"])
    return tabela.astype({"media": float, "limite_inferior": float, "limite_superior": float})


# ---------------------------------------------------------------- geração


def geracao_do_dia(series: Series, dia: date) -> pd.DataFrame | None:
    """Uma linha por hora, uma coluna por fonte. None em dia incompleto."""
    if not completo(series, dia):
        return None
    d = pd.DatetimeIndex([pd.Timestamp(dia)])
    return pd.DataFrame({f: series.geracao[f].reindex(d).iloc[0] for f in FONTES}, index=HORAS)


# ---------------------------------------------------------------- cortes


def _apurada(series: Series, dias: pd.DatetimeIndex) -> dict[str, bool]:
    return {f: bool(dias.isin(series.apurados[f]).all()) for f in FONTES_CORTADAS}


def _somar(series: Series, tabela: pd.DataFrame, tempo: str, dias: pd.DatetimeIndex, por: str, linhas=None) -> pd.DataFrame:
    """MWh na janela, por uma coluna e por fonte. Vazio na fonte sem todos os dias apurados."""
    recorte = tabela[tabela[tempo].isin(dias)]
    # Um código novo sairia da soma sem aviso.
    if linhas is not None and (novos := set(recorte[por]) - set(linhas)):
        raise ValueError(f"{por} desconhecido nos cortes: {', '.join(map(str, sorted(novos)))}")
    soma = recorte.pivot_table(index=por, columns="fonte", values="energia_nao_gerada_mwh", aggfunc="sum")
    soma = soma.reindex(index=linhas, columns=FONTES_CORTADAS).astype(float).fillna(0.0)
    for fonte, sim in _apurada(series, dias).items():
        if not sim:
            soma[fonte] = float("nan")
    return soma


def corte_por_dia(series: Series, dia: date, dias: int = ANO) -> pd.DataFrame:
    """MWh por dia e fonte: zero no dia sem corte, vazio no dia não apurado."""
    d = janela(dia, dias)
    soma = series.cortes.pivot_table(index="dia", columns="fonte", values="energia_nao_gerada_mwh", aggfunc="sum")
    soma = soma.reindex(index=d, columns=FONTES_CORTADAS).astype(float).fillna(0.0)
    return soma.where(pd.DataFrame({f: d.isin(series.apurados[f]) for f in FONTES_CORTADAS}, index=d))


def corte_por_razao(series: Series, dia: date, dias: int = JANELA) -> pd.DataFrame:
    return _somar(series, series.cortes, "dia", janela(dia, dias), "razao", list(RAZOES))


def corte_por_razao_e_dia(series: Series, dia: date, dias: int = JANELA) -> pd.DataFrame:
    """MWh por fonte, com o dia e a razão no índice."""
    return pd.concat({d: corte_por_razao(series, d, 1) for d in janela(dia, dias)}, names=["dia", "razao"])


def corte_por_hora(series: Series, dia: date, dias: int = JANELA) -> pd.DataFrame:
    """MWh em cada hora do dia, na média dos dias da janela. O dia sem corte conta como zero."""
    return _somar(series, series.cortes, "dia", janela(dia, dias), "hora", list(HORAS)) / dias


def corte_por_submercado(series: Series, dia: date, dias: int = JANELA) -> pd.DataFrame:
    return _somar(series, series.cortes, "dia", janela(dia, dias), "subsistema", list(SUBMERCADOS))


def corte_por_estado(series: Series, dia: date, dias: int = JANELA) -> pd.DataFrame:
    """MWh por estado e fonte, do maior total ao menor, só dos estados com corte.

    O volume cresce com o parque do estado. Sem a geração por estado, não diz quem
    perdeu a maior parcela, e a ordem não é uma classificação.
    """
    d = janela(dia, dias)
    recorte = series.usinas[series.usinas.data.isin(d)]
    soma = _somar(series, recorte, "data", d, "uf", sorted(recorte.uf.unique()))
    soma["total"] = soma.sum(axis=1)
    return soma[soma.total > 0].sort_values("total", ascending=False, kind="stable")


def corte_por_estado_e_mes(series: Series, dia: date, meses: int = 12) -> pd.DataFrame:
    """MWh por fonte, com o mês e o estado no índice. O mês do dia vai só até ele.

    O mês sem arquivo de nenhuma das fontes tem uma linha vazia, sem estado.
    """
    fim = pd.Timestamp(dia)
    primeiros = pd.date_range(end=fim.replace(day=1), periods=meses, freq="MS")
    tabelas = {}
    for p in primeiros:
        ultimo = min(p + pd.offsets.MonthEnd(0), fim)
        if any(_apurada(series, janela(ultimo, ultimo.day)).values()):
            tabela = corte_por_estado(series, ultimo, ultimo.day)[list(FONTES_CORTADAS)].sort_index()
        else:
            tabela = pd.DataFrame([[float("nan")] * 2], index=[None], columns=FONTES_CORTADAS)
        tabelas[f"{p:%Y-%m}"] = tabela
    return pd.concat(tabelas, names=["mes", "uf"])


# ---------------------------------------------------------------- intercâmbio


@dataclass(frozen=True)
class Fluxo:
    de: str
    para: str
    #: Média do dia, MWmed, no sentido de -> para.
    verificado: float
    #: None quando a fonte não traz o programado do dia inteiro. Negativo: programado no sentido oposto.
    programado: float | None


def intercambio(tabela: pd.DataFrame, dia: date) -> list[Fluxo] | None:
    """O fluxo médio de cada ligação no dia, do maior ao menor. None sem dado.

    O ONS usa duas convenções. Até 2025, o par é fixo e o sinal dá o sentido. Desde
    2026, o par segue o fluxo e troca de ordem quando ele inverte. Aqui cada ligação é
    posta em uma ordem só, com sinal, antes da média.
    """
    linhas = tabela[tabela.dia == pd.Timestamp(dia)]
    if linhas.empty:
        return None
    ordem = {s: i for i, s in enumerate(SUBMERCADOS)}
    direto = linhas.origem.map(ordem) <= linhas.destino.map(ordem)
    sinal = direto.map({True: 1.0, False: -1.0})
    ligacoes = pd.DataFrame(
        {
            "a": linhas.origem.where(direto, linhas.destino),
            "b": linhas.destino.where(direto, linhas.origem),
            "verificado": sinal * linhas.verificado_mwmed,
            "programado": sinal * linhas.programado_mwmed,
        }
    )
    fluxos = []
    for (a, b), g in ligacoes.groupby(["a", "b"]):
        verificado = estatistica.media(g.verificado)
        if verificado is None:
            continue
        programado = estatistica.media(g.programado) if g.programado.notna().all() else None
        if verificado < 0:
            a, b, verificado, programado = b, a, -verificado, None if programado is None else -programado
        fluxos.append(Fluxo(a, b, verificado, programado))
    return sorted(fluxos, key=lambda f: -f.verificado)


# ---------------------------------------------------------------- janela para armazenamento


def diferenca_no_dia(precos: pd.DataFrame) -> pd.Series:
    """A hora mais cara menos a mais barata de cada dia, R$/MWh. Vazia em dia incompleto."""
    return precos.max(axis=1, skipna=False) - precos.min(axis=1, skipna=False)


def margem_da_bateria(precos: pd.Series, horas: int, eficiencia: float = EFICIENCIA) -> float:
    """Média das `horas` mais caras menos a das mais baratas dividida pela eficiência, R$/MWh.

    Para vender 1 MWh, a bateria compra 1/eficiência. Negativa quando a diferença não
    paga a perda. Não é receita, e não considera a ordem entre carga e descarga.
    """
    if not 1 <= horas <= len(precos) // 2:
        raise ValueError(f"não há janela de {horas} horas em {len(precos)}")
    ordenados = precos.sort_values().to_numpy()
    return float(ordenados[-horas:].mean() - ordenados[:horas].mean() / eficiencia)


def janela_para_armazenamento(series: Series, dia: date) -> pd.DataFrame | None:
    """Uma linha por submercado. None quando falta alguma hora do CMO em algum deles."""
    linhas = {}
    for s in SUBMERCADOS:
        precos = series.cmo[s].reindex(pd.DatetimeIndex([pd.Timestamp(dia)])).iloc[0]
        if precos.isna().any():
            return None
        cara, barata = _extremo(precos, "maior"), _extremo(precos, "menor")
        linhas[s] = {
            "diferenca": cara.valor - barata.valor,
            "hora_mais_cara": cara.hora,
            "cmo_mais_caro": cara.valor,
            "hora_mais_barata": barata.hora,
            "cmo_mais_barato": barata.valor,
            **{f"bateria_{h}h": margem_da_bateria(precos, h) for h in HORAS_DA_BATERIA},
        }
    return pd.DataFrame.from_dict(linhas, orient="index")
