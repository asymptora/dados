"""Indicadores de operação e rede: carga, carga líquida, geração, cortes e intercâmbio, do ONS.

Carga líquida é a carga menos eólica, solar centralizada e MMGD. A MMGD é estimada
pelo ONS, e a carga líquida e a rampa herdam essa incerteza.

Corte é a energia não gerada por restrição de operação, nas usinas que o ONS apura, com
a regra atual do ONS em todo o período: o que a usina não tinha como entregar não é
corte. A conta está em docs/notas/parcela-cortada.md. A razão é a classificação do ONS:
a energética é sobra de energia, e não limite de rede.

Valores em MWmed e MWh, como na fonte. Dia que a fonte publicou incompleto fica fora
das contas de carga e geração. Dia sem corte vale zero; mês sem arquivo fica vazio.
Hora de geração que a coleta marcou como suspeita é trocada nas contas que juntam dias
(suspeitos.py), e não nos números do próprio dia.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from indicadores import estatistica, leitura, pagina, suspeitos
from indicadores.leitura import HORAS, faltas, grade
from indicadores.pagina import grafico, indicador, serie

SUBMERCADOS = ("SE", "S", "NE", "N")
SIN = "SIN"
FONTES = ("hidraulica", "termica", "nuclear", "eolica", "solar", "mmgd")
FONTES_CORTADAS = ("eolica", "solar")
#: O que a carga líquida desconta da carga.
FONTES_DA_LIQUIDA = ("eolica", "solar", "mmgd")
#: REL, indisponibilidade externa; CNF, confiabilidade elétrica; ENE, razão energética; PAR, parecer de acesso.
RAZOES = ("REL", "CNF", "ENE", "PAR")

#: MWh, a energia não gerada final. A regra é a mesma em todas as datas, então os dois
#: lados de 01/08/2025, quando o ONS mudou a apuração, se comparam.
CORTE = "energia_nao_gerada_regra_atual_mwh"
#: Onde a coluna é conta da Asymptora, e não valor do ONS: antes da mudança da regra, e em
#: 09/2026, que saiu em parte sem o teto da disponibilidade.
CORTE_CALCULADO = ((date.min, date(2025, 7, 31)), (date(2026, 9, 1), date(2026, 9, 30)))

#: O ONS apura a solar desde 04/2024. Antes, a soma das duas fontes teria só a eólica.
DUAS_FONTES = date(2024, 4, 1)
REGRA_DA_ASYMPTORA = "Até 31/07/2025 e em 09/2026, o corte é calculado pela Asymptora, com a regra atual do ONS"
PARQUE_CRESCEU = "O parque eólico e solar cresceu no período"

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

#: As fontes da página, na ordem da barra de situação.
CONJUNTOS = ("cmo-semi-horario", "curva-carga", "geracao-usina-2", "restricao_coff_eolica_usi", "restricao_coff_fotovoltaica", "intercambio-nacional")
NOMES_DAS_FONTES = {"hidraulica": "hidráulica", "termica": "térmica", "nuclear": "nuclear", "eolica": "eólica", "solar": "solar"}
#: Na ordem em que a página mostra.
NOMES_DAS_RAZOES = {"ENE": "razão energética", "REL": "indisponibilidade externa", "CNF": "confiabilidade elétrica", "PAR": "parecer de acesso"}
DIAS_DA_SEMANA = ("segundas-feiras", "terças-feiras", "quartas-feiras", "quintas-feiras", "sextas-feiras", "sábados", "domingos")
INCOMPLETO = "a fonte publicou o dia incompleto"
SEM_CORTE = "não há dado de corte do ONS para todo o período"
SEM_PARCELA = "falta corte ou geração das usinas apuradas em algum dia do período"

_CONJUNTOS_DO_DIA = ("curva-carga", "geracao-usina-2")
_CONJUNTO_DO_CORTE = {"eolica": "restricao_coff_eolica_usi", "solar": "restricao_coff_fotovoltaica"}


@dataclass(frozen=True)
class Series:
    #: SIN, MWmed, dia por hora.
    carga: pd.DataFrame
    liquida: pd.DataFrame
    #: A carga líquida das contas que juntam dias, com a geração suspeita trocada.
    liquida_das_contas: pd.DataFrame
    #: SIN, MWmed, por fonte.
    geracao: dict[str, pd.DataFrame]
    #: Dias com carga ou geração incompletas.
    incompletos: frozenset[pd.Timestamp]
    #: Uma linha por hora, submercado, fonte e razão, MWh.
    cortes: pd.DataFrame
    #: Uma linha por dia, usina e razão, MWh.
    usinas: pd.DataFrame
    #: A geração verificada das usinas em que o ONS apura corte, por hora, submercado e fonte, MWh.
    apurada: pd.DataFrame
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
        # Só a ausência do arquivo tira o mês. Uma linha vazia não diz nada dos outros dias.
        sem_arquivo = (falta.conjunto == _CONJUNTO_DO_CORTE[fonte]) & (falta.situacao == "ausente")
        meses = falta.data[sem_arquivo].dt.to_period("M")
        dias[fonte] = todos[~todos.to_period("M").isin(meses)]
    return dias


def liquida_das_contas(liquida: pd.DataFrame, geracao: pd.DataFrame) -> pd.DataFrame:
    """A carga líquida do SIN sem o efeito das horas de geração suspeitas.

    A troca é a de suspeitos.py, por fonte e submercado. Sem marca, volta a própria grade.
    """
    da_conta = geracao[geracao.fonte.isin(FONTES_DA_LIQUIDA)]
    for _, t in da_conta.groupby(["fonte", "subsistema"]):
        publicada = grade(t, "geracao_mwmed")
        marcas = suspeitos.marcados(t, "dia", "hora", publicada)
        if marcas.to_numpy().any():
            # A geração a mais sai da carga líquida: a diferença volta com o sinal dela.
            a_mais = (publicada - suspeitos.geracao(publicada, marcas)).where(marcas, 0.0)
            liquida = liquida + a_mais.reindex(index=liquida.index, columns=liquida.columns, fill_value=0.0)
    return liquida


def carregar(raiz: Path = leitura.RAIZ, desde: int | None = None) -> Series:
    liquida = leitura.ler("ons/carga-liquida-horaria", desde=desde, raiz=raiz)
    liquida = liquida[liquida.subsistema == SIN]
    por_submercado = leitura.ler("ons/geracao-horaria", desde=desde, raiz=raiz)
    geracao = por_submercado.groupby(["fonte", "dia", "hora"], as_index=False).geracao_mwmed.sum(min_count=1)
    cortes = leitura.ler("ons/cortes-horario", desde=desde, raiz=raiz)
    cmo = leitura.ler("ons/cmo-horario", desde=desde, raiz=raiz)
    falta = faltas(raiz, desde)
    publicada = grade(liquida, "carga_liquida_mwmed")
    return Series(
        carga=grade(liquida, "carga_mwmed"),
        liquida=publicada,
        liquida_das_contas=liquida_das_contas(publicada, por_submercado),
        geracao={f: grade(geracao[geracao.fonte == f], "geracao_mwmed") for f in FONTES},
        incompletos=frozenset(falta.data[falta.conjunto.isin(_CONJUNTOS_DO_DIA)]),
        cortes=cortes,
        usinas=leitura.ler("ons/cortes-usina-diario", desde=desde, raiz=raiz),
        apurada=leitura.ler("ons/geracao-apurada-horaria", desde=desde, raiz=raiz),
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
    valores = so_completos(series, series.liquida_das_contas, dias_iguais(dia)).dropna(how="all")
    return FaixaPorHora(valores.min(), valores.max(), len(valores))


def maiores_rampas(series: Series, dias: pd.DatetimeIndex, horas: int = HORAS_DA_RAMPA) -> pd.Series:
    """A maior rampa de cada dia, para comparar dias inteiros.

    Fica vazia no dia incompleto e no dia em que falta a véspera: sem ela, as primeiras
    horas não têm rampa, e a maior do dia pode ser outra.
    """
    corridos = pd.date_range(dias.min() - pd.Timedelta(days=1), dias.max(), freq="D")
    por_hora = rampas(series.liquida_das_contas.reindex(corridos), horas).reindex(dias)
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
    return so_completos(series, series.liquida_das_contas, d[d.day_of_week.isin(dias_da_semana)]).mean()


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
    soma = recorte.pivot_table(index=por, columns="fonte", values=CORTE, aggfunc="sum")
    soma = soma.reindex(index=linhas, columns=FONTES_CORTADAS).astype(float).fillna(0.0)
    for fonte, sim in _apurada(series, dias).items():
        if not sim:
            soma[fonte] = float("nan")
    return soma


def etiqueta_do_corte(periodo: dict, do_ons: str) -> str:
    """A do valor do ONS, ou "calculado" quando alguma data do período é conta da Asymptora."""
    inicio, fim = (date.fromisoformat(periodo[p]) for p in ("inicio", "fim"))
    return "calculado" if any(inicio <= ate and de <= fim for de, ate in CORTE_CALCULADO) else do_ons


def corte_por_dia(series: Series, dia: date, dias: int = ANO) -> pd.DataFrame:
    """MWh por dia e fonte: zero no dia sem corte, vazio no dia não apurado."""
    d = janela(dia, dias)
    soma = series.cortes.pivot_table(index="dia", columns="fonte", values=CORTE, aggfunc="sum")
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


def parcela_cortada(series: Series, dia: date, dias: int = JANELA) -> pd.Series:
    """Corte dividido por corte mais geração verificada, em %, por submercado e no SIN.

    As duas partes têm as mesmas usinas, e a geração entra em todas as horas, com corte
    ou sem. A soma vem antes da divisão. Vazia quando falta uma hora de alguma fonte.
    """
    d = janela(dia, dias)
    corte = corte_por_submercado(series, dia, dias).sum(axis=1, skipna=False)
    recorte = series.apurada[series.apurada.dia.isin(d)].dropna(subset=["geracao_verificada_mwh"])
    # Cada par de submercado e fonte tem as 24 horas dos dias em que aparece, e cada fonte, todos os dias.
    horas = recorte.groupby(["subsistema", "fonte", "dia"]).hora.nunique()
    dias_da_fonte = recorte.groupby("fonte").dia.nunique().reindex(FONTES_CORTADAS, fill_value=0)
    if (horas < len(HORAS)).any() or (dias_da_fonte < dias).any():
        return pd.Series(float("nan"), index=[*SUBMERCADOS, SIN])
    geracao = recorte.groupby("subsistema").geracao_verificada_mwh.sum()
    if novos := set(geracao.index) - set(SUBMERCADOS):
        raise ValueError(f"submercado desconhecido na geração apurada: {', '.join(sorted(novos))}")
    geracao = geracao.reindex(SUBMERCADOS, fill_value=0.0)
    corte[SIN], geracao[SIN] = corte.sum(skipna=False), geracao.sum()
    possivel = corte + geracao
    return 100 * corte / possivel.where(possivel > 0)


def anos_comparaveis(dia: date) -> dict[int, date]:
    """O fim da mesma janela em cada ano anterior, só onde a eólica e a solar já são apuradas."""
    fins = {ano: estatistica.mesma_data(dia, ano) for ano in range(DUAS_FONTES.year, dia.year)}
    return {ano: fim for ano, fim in fins.items() if janela(fim, JANELA)[0].date() >= DUAS_FONTES}


def _nome_da_janela(fim: date) -> str:
    """O ano da janela ou, quando ela cruza dois, "2026/27"."""
    inicio = janela(fim, JANELA)[0]
    return str(fim.year) if inicio.year == fim.year else f"{inicio.year}/{fim.year % 100:02d}"


def contra_outros_anos(conta: Callable[[date], float], valor: float, dia: date) -> dict | None:
    """O valor contra a mesma janela dos anos anteriores. None quando nenhum tem as duas fontes."""
    fins = list(anos_comparaveis(dia).values())
    if not fins:
        return None
    nomes = list(dict.fromkeys(_nome_da_janela(f) for f in (fins[0], fins[-1])))
    da_asymptora = any(etiqueta_do_corte(pagina.periodo(f, JANELA), "") for f in (*fins, dia))
    aviso = ". ".join(([REGRA_DA_ASYMPTORA] if da_asymptora else []) + [PARQUE_CRESCEU])
    return pagina.referencia(f"mesma janela, {' a '.join(nomes)}", valor, [conta(f) for f in fins], aviso)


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


# ---------------------------------------------------------------- arquivo da página


def na_hora(hora: int) -> str:
    return f"{'à' if hora == 1 else 'às'} {hora}h"


def das_horas(fim: int, horas: int) -> str:
    """O intervalo que termina em `fim`: "das 15h às 18h"."""
    inicio = (fim - horas) % 24
    return f"{'da' if inicio == 1 else 'das'} {inicio}h{' do dia anterior' if fim < horas else ''} {na_hora(fim)}"


def menos_o_corte(series: Series, dia: date) -> pd.Series:
    """A carga líquida de cada hora se o corte do dia tivesse sido gerado, MWmed. Vazia sem as duas fontes."""
    corte = _somar(series, series.cortes, "dia", janela(dia, 1), "hora", list(HORAS)).sum(axis=1, skipna=False)
    # MWh em uma hora é MWmed.
    return so_completos(series, series.liquida, janela(dia, 1)).iloc[0] - corte


def _dias_iguais_na_tela(dia: date, quantos: int = DIAS_IGUAIS) -> str:
    return f"{quantos} {DIAS_DA_SEMANA[dia.weekday()]}"


def _tabela(periodo: dict, etiqueta: str, metodo: str | None, colunas: list[tuple], linhas: list[list], motivo: str = pagina.SEM_DADO, **extra) -> dict:
    bloco = {
        "periodo": periodo,
        "etiqueta": etiqueta,
        "fonte": "ONS",
        "metodo": metodo,
        "colunas": [dict(zip(("id", "rotulo", "unidade"), c)) for c in colunas],
        "linhas": [[v if isinstance(v, str) else pagina.numero(v) for v in linha] for linha in linhas],
    }
    return bloco | extra | ({} if linhas else {"motivo": motivo})


def _indicadores(s: Series, dia: date) -> dict:
    hoje, trinta, iguais = pagina.periodo(dia), pagina.periodo(dia, JANELA), dias_iguais(dia)
    descricao = f"{_dias_iguais_na_tela(dia)} anteriores"
    menor, rampa = menor_carga_liquida(s, dia), maior_rampa(s, dia, HORAS_DA_RAMPA)
    menor_gw, rampa_gw = menor and menor.valor / 1000, rampa and rampa.valor / 1000
    menores = so_completos(s, s.liquida_das_contas, iguais).min(axis=1) / 1000

    def corte_em(fim: date) -> float:
        return corte_por_razao(s, fim).sum(axis=1, skipna=False).sum(skipna=False) / 1000

    def parcela_em(fim: date) -> float:
        return parcela_cortada(s, fim)[SIN]

    corte, parcela = corte_em(dia), parcela_em(dia)
    return {
        "menor_carga_liquida": indicador(menor_gw, "GW", hoje, "calculado", "ONS", "carga-liquida", recorte=menor and na_hora(menor.hora), referencia=pagina.referencia(descricao, menor_gw, menores), motivo=INCOMPLETO),
        "maior_rampa": indicador(rampa_gw, f"GW em {HORAS_DA_RAMPA} horas", hoje, "calculado", "ONS", "carga-liquida", recorte=rampa and das_horas(rampa.hora, HORAS_DA_RAMPA), referencia=pagina.referencia(descricao, rampa_gw, maiores_rampas(s, iguais) / 1000), motivo=INCOMPLETO),
        "corte_30_dias": indicador(corte, "GWh", trinta, etiqueta_do_corte(trinta, "preliminar"), "ONS", "cortes-de-geracao", recorte=SIN, referencia=contra_outros_anos(corte_em, corte, dia), motivo=SEM_CORTE),
        "parcela_cortada": indicador(parcela, "% da geração possível", trinta, "calculado", "ONS", "cortes-de-geracao", recorte=SIN, referencia=contra_outros_anos(parcela_em, parcela, dia), motivo=SEM_PARCELA),
    }


def _graficos(s: Series, dia: date) -> dict:
    hoje, trinta, ano = pagina.periodo(dia), pagina.periodo(dia, JANELA), pagina.periodo(dia, ANO)
    um, horas = janela(dia, 1), [f"{h}h" for h in HORAS]
    faixa = faixa_por_hora(s, dia)
    iguais = _dias_iguais_na_tela(dia, faixa.amostra or DIAS_IGUAIS)
    g = {
        "carga-e-carga-liquida": grafico("GW", hoje, "calculado", "ONS", "carga-liquida", horas, [
            serie("carga", "carga", so_completos(s, s.carga, um).iloc[0] / 1000, INCOMPLETO),
            serie("carga_liquida", "carga líquida", so_completos(s, s.liquida, um).iloc[0] / 1000, INCOMPLETO),
            serie("minimo", f"mínima da hora em {iguais}", faixa.minimo.reindex(HORAS) / 1000),
            serie("maximo", f"máxima da hora em {iguais}", faixa.maximo.reindex(HORAS) / 1000),
            serie("carga_liquida_menos_corte", "carga líquida menos o corte", menos_o_corte(s, dia) / 1000, SEM_CORTE),
        ]),
    }

    def corte(nome: str, unidade: str, eixo: list[str], series: list[dict]) -> None:
        g[nome] = grafico(unidade, trinta, etiqueta_do_corte(trinta, "preliminar"), "ONS", "cortes-de-geracao", eixo, series)

    por_hora = corte_por_hora(s, dia) / 1000
    corte("corte-por-hora-do-dia", "GWh por hora, média do período", horas, [serie(f, NOMES_DAS_FONTES[f], por_hora[f], SEM_CORTE) for f in FONTES_CORTADAS])
    razoes = corte_por_razao(s, dia).sum(axis=1, skipna=False).reindex(list(NOMES_DAS_RAZOES)) / 1000
    total = razoes.sum(skipna=False)
    corte("corte-por-razao", "GWh", list(NOMES_DAS_RAZOES.values()), [serie("corte", "eólica e solar", razoes, SEM_CORTE)])
    corte("parcela-por-razao", "% do corte", list(NOMES_DAS_RAZOES.values()), [serie("parcela", "parcela do corte", 100 * razoes / (total if total else float("nan")), "não houve corte no período" if total == 0 else SEM_CORTE)])
    submercados = [pagina.SUBMERCADOS[x][0] for x in SUBMERCADOS]
    corte("corte-por-submercado", "GWh", submercados, [serie("corte", "eólica e solar", corte_por_submercado(s, dia).sum(axis=1, skipna=False) / 1000, SEM_CORTE)])
    g["parcela-cortada-por-submercado"] = grafico("% da geração possível", trinta, "calculado", "ONS", "cortes-de-geracao", submercados, [serie("parcela_cortada", "eólica e solar", parcela_cortada(s, dia)[list(SUBMERCADOS)], SEM_PARCELA)])

    geracao = geracao_do_dia(s, dia)
    for f in FONTES:
        valores = [None] * len(HORAS) if geracao is None else geracao[f] / 1000
        # A soma das usinas é conta nossa. A MMGD não é medida: o ONS a estima.
        rotulo, etiqueta = ("MMGD, estimada pelo ONS", "estimado") if f == "mmgd" else (NOMES_DAS_FONTES[f], "calculado")
        g[f"geracao-{f}"] = grafico("GW", hoje, etiqueta, "ONS", "geracao-por-fonte", horas, [serie("geracao", rotulo, valores, INCOMPLETO)], recorte=SIN)

    trimestre = pagina.periodo(dia, 7 * SEMANAS)
    nomes = ("dois_anos_antes", "um_ano_antes", "atual")
    for tipo, dias_da_semana in TIPOS_DE_DIA.items():
        linhas = [serie(nome, str(a), perfil(s, fim, dias_da_semana) / 1000) for nome, (a, fim) in zip(nomes, fins_por_ano(dia))]
        g[f"carga-liquida-{tipo.replace(' ', '-')}"] = grafico("GW, média da hora", trimestre, "calculado", "ONS", "carga-liquida", horas, linhas[::-1], recorte=f"SIN, {tipo}, {7 * SEMANAS} dias de cada ano")

    dias = janela(dia, ANO)
    eixo = [str(d.date()) for d in dias]
    medias, cortes = media_por_dia(s, dia) / 1000, corte_por_dia(s, dia) / 1000
    g["carga-12-meses"] = grafico("GW", ano, "calculado", "ONS", "carga-liquida", eixo, [serie("carga", "carga média do dia", medias.carga), serie("carga_liquida", "carga líquida média do dia", medias.carga_liquida)])
    g["corte-12-meses"] = grafico("GWh por dia", ano, "calculado", "ONS", "cortes-de-geracao", eixo, [serie(f, NOMES_DAS_FONTES[f], cortes[f], SEM_CORTE) for f in FONTES_CORTADAS])
    g["janela-12-meses"] = grafico("R$/MWh", ano, "calculado", "ONS", "janela-para-armazenamento", eixo, [serie("diferenca", "hora mais cara menos a mais barata", diferenca_no_dia(s.cmo["SE"]).reindex(dias))], recorte="SE/CO")
    return g


def _tabelas(s: Series, dia: date) -> dict:
    hoje, trinta = pagina.periodo(dia), pagina.periodo(dia, JANELA)
    nome = {x: pagina.SUBMERCADOS[x][0] for x in SUBMERCADOS}
    rampas_medias = rampa_por_ano(s, dia)
    sete = carga_liquida_dos_ultimos_dias(s, dia)
    estados = corte_por_estado(s, dia)
    meses = corte_por_estado_e_mes(s, dia)
    doze_meses = {"inicio": f"{meses.index[0][0]}-01", "fim": str(dia)}
    fluxos = intercambio(s.intercambio, dia) or []
    baterias = janela_para_armazenamento(s, dia)
    return {
        "rampa-por-ano": _tabela(pagina.periodo(dia, 7 * SEMANAS), "calculado", "carga-liquida", [
            ("tipo_de_dia", "tipo de dia", None), ("ano", "ano", None), ("media", "média da maior rampa de 3 horas do dia", "GW"),
            ("limite_inferior", "limite inferior do intervalo de 95%", "GW"), ("limite_superior", "limite superior do intervalo de 95%", "GW"), ("dias", "dias", "dias"),
        ], [[r.tipo_de_dia, str(r.ano), r.media / 1000, r.limite_inferior / 1000, r.limite_superior / 1000, int(r.dias)] for r in rampas_medias.itertuples()], intervalo={
            "nivel": NIVEL, "metodo": f"sorteio, com reposição, de semanas inteiras entre as {SEMANAS} da janela, contadas do último dia; limites nos percentis 2,5 e 97,5 da média",
            "sorteios": SORTEIOS, "semente": SEMENTE,
        }),
        "carga-liquida-7-dias": _tabela(pagina.periodo(dia, 7), "calculado", "carga-liquida", [("data", "dia", None), ("hora", "hora", None), ("carga_liquida", "carga líquida", "MWmed")],
            [[str(d.date()), f"{h}h", v] for d, linha in sete.iterrows() for h, v in linha.items()]),
        "corte-por-estado": _tabela(trinta, etiqueta_do_corte(trinta, "preliminar"), "cortes-de-geracao", [("uf", "estado", None), ("eolica", "eólica", "GWh"), ("solar", "solar", "GWh"), ("total", "total", "GWh")],
            [[uf, l.eolica / 1000, l.solar / 1000, (l.eolica + l.solar) / 1000] for uf, l in estados.iterrows()], SEM_CORTE),
        "corte-por-estado-e-mes": _tabela(doze_meses, "calculado", "cortes-de-geracao", [("mes", "mês", None), ("uf", "estado", None), ("eolica", "eólica", "GWh"), ("solar", "solar", "GWh")],
            [[mes, uf if isinstance(uf, str) else None, l.eolica / 1000, l.solar / 1000] for (mes, uf), l in meses.iterrows()], SEM_CORTE),
        "intercambio": _tabela(hoje, "calculado", "intercambio", [("de", "de", None), ("para", "para", None), ("verificado", "verificado, média do dia", "GW"), ("programado", "programado, média do dia", "GW")],
            [[nome[f.de], nome[f.para], f.verificado / 1000, None if f.programado is None else f.programado / 1000] for f in fluxos]),
        "janela-para-armazenamento": _tabela(hoje, "calculado", "janela-para-armazenamento", [
            ("submercado", "submercado", None), ("diferenca", "hora mais cara menos a mais barata", "R$/MWh"), ("hora_mais_cara", "hora mais cara", None), ("hora_mais_barata", "hora mais barata", None),
            *((f"bateria_{h}h", f"bateria de {h} h, eficiência de {EFICIENCIA:.0%}", "R$/MWh") for h in HORAS_DA_BATERIA),
        ], [] if baterias is None else [[nome[x], l.diferenca, f"{l.hora_mais_cara:.0f}h", f"{l.hora_mais_barata:.0f}h", *(l[f"bateria_{h}h"] for h in HORAS_DA_BATERIA)] for x, l in baterias.iterrows()], "falta alguma hora do CMO no dia"),
    }


def montar(ctx: pagina.Contexto) -> dict:
    """O arquivo do painel Operação e rede."""
    dia = ctx.dia_da_pagina(CONJUNTOS)
    # A janela mais antiga da rampa começa dois anos e 91 dias antes; a do corte, em 2024.
    s = carregar(ctx.raiz, desde=min(dia.year - ANOS_COMPARADOS, DUAS_FONTES.year))
    return pagina.arquivo("operacao", ctx, dia, CONJUNTOS, _indicadores(s, dia), _graficos(s, dia), _tabelas(s, dia))
