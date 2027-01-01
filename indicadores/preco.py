"""Indicadores de preço: CMO do ONS, PLD da CCEE e preço capturado pelas fontes.

CMO e PLD não são sinônimos. O CMO não tem piso nem teto, e valor negativo existe
na fonte. O PLD é limitado pela ANEEL, ano a ano (referencias/limites-pld.csv).

As contas partem de uma grade: uma linha por dia, 24 colunas de hora. Um dia sem as
24 horas fica todo vazio, sem estimativa, e não entra em conta nenhuma. Uma hora que a
coleta marcou como suspeita é trocada nas contas (suspeitos.py), e não no publicado.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from indicadores import estatistica, hidrologia, leitura, pagina, suspeitos, valores
from indicadores.leitura import HORAS, dias_completos, grade
from indicadores.pagina import SUBMERCADOS as NOMES
from indicadores.pagina import grafico, indicador, linha, serie

SUBMERCADOS = ("SE", "S", "NE", "N")
#: Primeiro ano de cada série na conta: o começo do CMO, da geração por fonte e do PLD.
CMO_DESDE, GERACAO_DESDE, PLD_DESDE = 2020, 2023, 2021

JANELA = 30
#: Diferença contra o SE/CO, em R$/MWh, acima da qual a hora está descolada.
DESCOLADO = 1.0
#: Variações diárias que faltam sem anular o desvio de 30 dias.
MINIMO_DE_VARIACOES = 20
#: Dias com dado para um mês ter preço capturado.
MINIMO_DE_DIAS_NO_MES = 10


def limites_do_pld(raiz: Path = leitura.RAIZ) -> pd.DataFrame:
    """Piso e tetos por ano, com o ato da ANEEL de cada um."""
    return pd.read_csv(raiz / "referencias" / "limites-pld.csv", comment="#", index_col="ano")


@dataclass(frozen=True)
class Series:
    cmo: dict[str, pd.DataFrame]
    pld: dict[str, pd.DataFrame]
    #: Geração por (fonte, submercado). Aqui a hora que falta fica vazia, e o dia não é descartado.
    geracao: dict[tuple[str, str], pd.DataFrame]
    limites: pd.DataFrame
    #: O CMO como o ONS publicou, com a hora suspeita. Só para o gráfico do valor publicado.
    cmo_publicado: dict[str, pd.DataFrame]


def _geracao(tabela: pd.DataFrame) -> pd.DataFrame:
    publicada = grade(tabela, "geracao_mwmed")
    return suspeitos.geracao(publicada, suspeitos.marcados(tabela, "dia", "hora", publicada))


def carregar(raiz: Path = leitura.RAIZ, fontes: tuple[str, ...] = ("solar", "eolica")) -> Series:
    cmo = leitura.ler("ons/cmo-horario", desde=CMO_DESDE, raiz=raiz)
    pld = leitura.ler("ccee/pld-horario", desde=PLD_DESDE, raiz=raiz)
    geracao = leitura.ler("ons/geracao-horaria", desde=GERACAO_DESDE, raiz=raiz)
    do_cmo = {s: [dias_completos(g) for g in suspeitos.cmo(cmo[cmo.subsistema == s])] for s in SUBMERCADOS}
    return Series(
        cmo={s: das_contas for s, (_, das_contas) in do_cmo.items()},
        pld={s: dias_completos(grade(pld[pld.submercado == s], "pld_rs_mwh")) for s in SUBMERCADOS},
        geracao={
            (f, s): _geracao(t)
            for (f, s), t in geracao[geracao.fonte.isin(fontes)].groupby(["fonte", "subsistema"])
        },
        limites=limites_do_pld(raiz),
        cmo_publicado={s: publicado for s, (publicado, _) in do_cmo.items()},
    )


# ---------------------------------------------------------------- recortes


def janela(precos: pd.DataFrame, dia: date, dias: int = JANELA) -> pd.DataFrame:
    """Os `dias` dias corridos encerrados em `dia`; o que falta na série vem vazio."""
    return precos.reindex(pd.date_range(end=pd.Timestamp(dia), periods=dias, freq="D"))


def meses(dia: date, quantos: int = 12) -> list[pd.DatetimeIndex]:
    """Os dias de cada um dos últimos meses; o mês do dia vai só até ele."""
    fim = pd.Timestamp(dia)
    primeiros = pd.date_range(end=fim.replace(day=1), periods=quantos, freq="MS")
    return [pd.date_range(p, min(p + pd.offsets.MonthEnd(0), fim), freq="D") for p in primeiros]


def _completos(precos: pd.DataFrame) -> pd.DataFrame:
    return precos.dropna(how="any")


def _faltam_demais(precos: pd.DataFrame) -> bool:
    return 2 * len(_completos(precos)) < len(precos)


# ---------------------------------------------------------------- nível


def medio(precos: pd.DataFrame) -> float | None:
    """Média das horas de um recorte. None quando falta mais da metade dos dias."""
    return None if precos.empty or _faltam_demais(precos) else estatistica.media(_completos(precos).to_numpy().ravel())


def medio_por_dia(precos: pd.DataFrame) -> pd.Series:
    return precos.mean(axis=1, skipna=False)


def medio_por_mes(precos: pd.DataFrame, dia: date, quantos: int = 12) -> pd.Series:
    """Média dos dias de cada mês, com os dias que existem."""
    diario = medio_por_dia(precos)
    return pd.Series({f"{m[0]:%Y-%m}": estatistica.media(diario.reindex(m)) for m in meses(dia, quantos)}, dtype=float)


def mesma_janela(precos: pd.DataFrame, dia: date, dias: int = JANELA) -> pd.Series:
    """Média da mesma janela em cada ano, um a um, até o do dia.

    Entra o ano em que a janela inteira cabe na série. Vazio onde falta mais da metade.
    """
    if precos.empty:
        return pd.Series(dtype=float)
    fins = {a: estatistica.mesma_data(dia, a) for a in range(precos.index.min().year, dia.year + 1)}
    cabem = {a: f for a, f in fins.items() if pd.Timestamp(f) - pd.Timedelta(days=dias - 1) >= precos.index.min()}
    return pd.Series({a: medio(janela(precos, f, dias)) for a, f in cabem.items()}, dtype=float)


def nome_da_janela(ano: int, dia: date, dias: int = JANELA) -> str:
    """O ano em que a janela termina ou, se ela começa no ano anterior, os dois: "2026/27"."""
    inicio = estatistica.mesma_data(dia, ano) - timedelta(days=dias - 1)
    return str(ano) if inicio.year == ano else f"{inicio.year}/{ano % 100:02d}"


def por_hora(precos: pd.DataFrame, centro: float = 80) -> pd.DataFrame:
    """Média, mediana e faixa central de cada hora do dia, entre os dias de um recorte."""
    lado = (100 - centro) / 200
    colunas = {
        "media": estatistica.media,
        "inferior": lambda v: estatistica.quantil(v, lado),
        "mediana": estatistica.mediana,
        "superior": lambda v: estatistica.quantil(v, 1 - lado),
    }
    falta = precos.empty or _faltam_demais(precos)
    return pd.DataFrame({nome: [None if falta else conta(precos[h]) for h in HORAS] for nome, conta in colunas.items()}, index=HORAS, dtype=float)


# ---------------------------------------------------------------- piso


def _piso(precos: pd.DataFrame, limites: pd.DataFrame) -> pd.Series:
    """O piso do ano de cada dia; vazio no ano sem limite no arquivo."""
    return pd.Series(precos.index.year, index=precos.index).map(limites["piso"])


def _parcela(condicao: pd.DataFrame, precos: pd.DataFrame, piso: pd.Series) -> float | None:
    if precos.empty or piso.isna().any() or _faltam_demais(precos):
        return None
    dias = _completos(precos).index
    return float(100 * condicao.loc[dias].to_numpy().mean())


def horas_no_piso(pld: pd.DataFrame, limites: pd.DataFrame) -> float | None:
    """Parcela das horas com PLD igual ao piso do ano, em %."""
    piso = _piso(pld, limites)
    return _parcela(pld.eq(piso, axis=0), pld, piso)


def horas_abaixo_do_piso(cmo: pd.DataFrame, limites: pd.DataFrame) -> float | None:
    """Parcela das horas com CMO menor que o piso do PLD do ano, em %."""
    piso = _piso(cmo, limites)
    return _parcela(cmo.lt(piso, axis=0), cmo, piso)


def por_mes(conta, precos: pd.DataFrame, limites: pd.DataFrame, dia: date, quantos: int = 12) -> pd.Series:
    """`horas_no_piso` ou `horas_abaixo_do_piso` em cada mês."""
    return pd.Series({f"{m[0]:%Y-%m}": conta(precos.reindex(m), limites) for m in meses(dia, quantos)}, dtype=float)


# ---------------------------------------------------------------- captura


@dataclass(frozen=True)
class Captura:
    #: Preço médio de cada MWh gerado, R$/MWh.
    preco: float
    #: Sobre a média simples do preço nas horas dos mesmos dias. None com média zero.
    razao: float | None
    geracao_mwh: float
    dias: int


def captura(geracao: pd.DataFrame, precos: pd.DataFrame, minimo_de_dias: int) -> Captura | None:
    """Preço médio ponderado pela geração horária, nos dias com os dois dados.

    Mede o perfil horário da fonte, e não a receita da usina. Hora sem geração na
    fonte não pesa. A média simples usa as 24 horas dos mesmos dias, para o
    numerador e o denominador falarem do mesmo período.
    """
    dias = precos.index[precos.notna().all(axis=1)].intersection(geracao.index[geracao.notna().any(axis=1)])
    if len(dias) < max(minimo_de_dias, 1):
        return None
    g, p = geracao.loc[dias, HORAS].to_numpy(), precos.loc[dias, HORAS].to_numpy()
    total = float(np.nansum(g))
    if total <= 0:
        return None
    preco = float(np.nansum(g * p)) / total
    simples = float(p.mean())
    return Captura(preco, preco / simples if simples > 0 else None, total, len(dias))


def captura_na_janela(geracao: pd.DataFrame, precos: pd.DataFrame, dia: date, dias: int = JANELA) -> Captura | None:
    return captura(janela(geracao, dia, dias), janela(precos, dia, dias), minimo_de_dias=dias - dias // 2)


def captura_por_mes(geracao: pd.DataFrame, precos: pd.DataFrame, dia: date, quantos: int = 12) -> pd.DataFrame:
    linhas = {}
    for m in meses(dia, quantos):
        c = captura(geracao.reindex(m), precos.reindex(m), MINIMO_DE_DIAS_NO_MES)
        linhas[f"{m[0]:%Y-%m}"] = {"preco": c and c.preco, "razao": c and c.razao}
    return pd.DataFrame.from_dict(linhas, orient="index", dtype=float)


def ultimo_dia_comum(*series: pd.DataFrame) -> date:
    """O último dia em que todas têm dado: onde a janela de captura termina."""
    comuns = set.intersection(*(set(s.index[s.notna().any(axis=1)]) for s in series))
    if not comuns:
        raise ValueError("as séries não têm nenhum dia em comum")
    return max(comuns).date()


# ---------------------------------------------------------------- variação no dia e entre dias


def ponta_menos_vale(precos: pd.DataFrame) -> pd.Series:
    """A hora mais cara menos a mais barata, por dia."""
    return precos.max(axis=1, skipna=False) - precos.min(axis=1, skipna=False)


def volatilidade(precos: pd.DataFrame, dias: int = JANELA) -> pd.Series:
    """Desvio padrão amostral das variações diárias do preço médio, em R$/MWh.

    Variação em reais, e não em %: o CMO passa semanas perto de zero, e a divisão
    por ele explode. Variação com um dos dois dias vazio não entra.
    """
    variacao = medio_por_dia(precos).diff()
    desvio = pd.Series(np.nan, index=variacao.index)
    # A primeira variação só existe no segundo dia. Cada janela é calculada inteira:
    # a conta corrida do pandas soma e subtrai valores, e acumula erro.
    for fim in range(dias, len(variacao)):
        existem = estatistica.presentes(variacao.iloc[fim - dias + 1 : fim + 1])
        if existem.size >= MINIMO_DE_VARIACOES:
            desvio.iloc[fim] = existem.std(ddof=1)
    return desvio


def faixa_da_volatilidade(desvio: pd.Series, dias: pd.DatetimeIndex) -> pd.DataFrame:
    """Mínimo, mediana e máximo da mesma data em cada ano anterior da série."""
    primeiro = desvio.index.min().year
    linhas = []
    for d in dias:
        f = estatistica.faixa(estatistica.na_mesma_data(desvio, d.date(), d.year - primeiro))
        linhas.append({} if f is None else {"minimo": f.minimo, "mediana": f.mediana, "maximo": f.maximo})
    return pd.DataFrame(linhas, index=dias, columns=["minimo", "mediana", "maximo"], dtype=float)


def descolamento(cmo: pd.DataFrame, referencia: pd.DataFrame) -> pd.DataFrame:
    """Horas do dia com diferença acima de R$ 1/MWh contra o SE/CO, e a soma delas.

    A fonte tem duas casas; a diferença é arredondada a elas, porque em binário
    2,14 menos 1,14 passa de 1.
    """
    diferenca = (cmo - referencia).abs().round(2)
    fora = diferenca > DESCOLADO
    completos = diferenca.notna().all(axis=1)
    return pd.DataFrame({"horas": fora.sum(axis=1).where(completos), "soma": diferenca.where(fora, 0.0).sum(axis=1).where(completos)})


def descolamento_por_mes(cmo: pd.DataFrame, referencia: pd.DataFrame, dia: date, quantos: int = 12) -> pd.DataFrame:
    """Horas, dias com alguma hora e diferença média dessas horas, em cada mês."""
    diario = descolamento(cmo, referencia)
    linhas = {}
    for m in meses(dia, quantos):
        d = diario.reindex(m).dropna()
        horas = d["horas"].sum()
        linhas[f"{m[0]:%Y-%m}"] = {
            "horas": horas if len(d) else None,
            "dias": (d["horas"] > 0).sum() if len(d) else None,
            "diferenca_media": d["soma"].sum() / horas if horas else None,
        }
    return pd.DataFrame.from_dict(linhas, orient="index", dtype=float)


def permanencia(precos: pd.DataFrame) -> pd.Series:
    """O valor superado em cada parcela das horas de um recorte, de 0% a 100%."""
    horas = _completos(precos).to_numpy().ravel()
    return pd.Series({p: estatistica.quantil(horas, 1 - p / 100) for p in range(101)}, dtype=float)


# ---------------------------------------------------------------- a página

CONJUNTOS = ("cmo-semi-horario", "geracao-usina-2", "ear-diario-por-subsistema", "pld_horario")
#: Submercado dos quatro indicadores e da captura: o de maior geração eólica e solar.
DESTAQUE = "NE"
_EIXO_DE_HORAS = [f"{h}h" for h in HORAS]


def linhas_do_piso(limites: pd.DataFrame, dia: date, dias: int = JANELA) -> list[dict]:
    """O piso do PLD do ano do dia e, na virada do ano, também o do ano anterior."""
    inicio = date.fromisoformat(pagina.periodo(dia, dias)["inicio"])
    conhecidos = [a for a in range(dia.year, inicio.year - 1, -1) if a in limites.index]
    if inicio.year == dia.year:
        return [linha("piso", "piso do PLD", limites["piso"][a]) for a in conhecidos]
    return [linha("piso" if a == dia.year else f"piso_{a}", f"piso do PLD em {a}", limites["piso"][a]) for a in conhecidos]


#: Para o valor em reais que se compara com o de outros anos.
SEM_CORRECAO = "Valores correntes, sem correção pela inflação"


def _contra_outros_anos(valores: dict[int, float | None], dia: date, aviso: str | None = None) -> dict | None:
    """A mesma janela dos anos anteriores como referência do ano do dia."""
    antes = [a for a in valores if a < dia.year]
    if not antes:
        return None
    # O nome da faixa diz só os anos que têm valor: em janeiro, a janela de 2023 começa antes da geração por fonte.
    com_valor = [a for a in antes if valores[a] is not None] or antes
    return pagina.referencia(f"mesma janela, {nome_da_janela(min(com_valor), dia)} a {nome_da_janela(max(com_valor), dia)}", valores.get(dia.year), [valores[a] for a in antes], aviso)


def _cada_ano(conta, precos: pd.DataFrame, dia: date) -> dict[int, float | None]:
    """A conta na mesma janela de cada ano, desde o primeiro em que ela cabe na série."""
    anos = range(precos.index.min().year, dia.year + 1)
    fins = {a: estatistica.mesma_data(dia, a) for a in anos}
    return {a: conta(f) for a, f in fins.items() if janela(precos, f).index[0] >= precos.index.min()}


def _indicadores(s: Series, dia: date) -> dict:
    pld, recorte = s.pld[DESTAQUE], NOMES[DESTAQUE][0]
    trinta = pagina.periodo(dia, JANELA)

    def bloco(conta, unidade: str, etiqueta: str, fonte: str, metodo: str, aviso: str | None = None) -> dict:
        valores = _cada_ano(conta, pld, dia)
        return indicador(valores.get(dia.year), unidade, trinta, etiqueta, fonte, metodo, recorte=recorte, referencia=_contra_outros_anos(valores, dia, aviso))

    blocos = {
        "pld_medio": bloco(lambda f: medio(janela(pld, f)), "R$/MWh", "calculado", "CCEE", "cmo-e-pld", SEM_CORRECAO),
        "horas_no_piso": bloco(lambda f: horas_no_piso(janela(pld, f), s.limites), "% das horas", "calculado", "CCEE", "cmo-e-pld"),
    }
    for fonte in ("solar", "eolica"):
        geracao = s.geracao[fonte, DESTAQUE]
        # A geração por fonte começa depois do PLD: só entram os anos com os dois.
        capturas = {a: c for a, c in _cada_ano(lambda f: captura_na_janela(geracao, pld, f), pld, dia).items() if a >= GERACAO_DESDE}
        for nome, campo, unidade in (("preco_capturado", "preco", "R$/MWh"), ("razao_de_captura", "razao", "preço capturado sobre o PLD médio")):
            valores = {a: c and getattr(c, campo) for a, c in capturas.items()}
            blocos[f"{nome}_{fonte}"] = indicador(valores.get(dia.year), unidade, trinta, "calculado", "CCEE e ONS", "preco-capturado", recorte=recorte, referencia=_contra_outros_anos(valores, dia, SEM_CORRECAO if unidade == "R$/MWh" else None))
    return blocos


def _graficos(s: Series, armazenamento: pd.DataFrame, dia: date) -> dict:
    trinta, ano = pagina.periodo(dia, JANELA), pagina.periodo(dia, 365)
    lista_de_meses = meses(dia)
    doze = {"inicio": str(lista_de_meses[0][0].date()), "fim": str(dia)}
    eixo_de_meses = [f"{m[0]:%Y-%m}" for m in lista_de_meses]
    eixo_de_30 = [str(d.date()) for d in janela(s.cmo["SE"], dia).index]
    eixo_do_ano = [str(d.date()) for d in janela(s.cmo["SE"], dia, 365).index]
    piso = linhas_do_piso(s.limites, dia)
    se, destaque = s.cmo["SE"], NOMES[DESTAQUE][0]

    hora, hora_do_pld = por_hora(janela(se, dia)), por_hora(janela(s.pld["SE"], dia))
    razoes = {f: captura_por_mes(s.geracao[f, DESTAQUE], s.pld[DESTAQUE], dia)["razao"] for f in ("solar", "eolica")}
    cada_ano = mesma_janela(se, dia)
    desvio = volatilidade(se)
    faixa = faixa_da_volatilidade(desvio, pd.DatetimeIndex(eixo_do_ano))

    g = {
        "cmo-por-hora": grafico("R$/MWh", trinta, "calculado", "CCEE e ONS", "cmo-e-pld", _EIXO_DE_HORAS, [
            serie("mediana", "CMO, mediana da hora", hora["mediana"]),
            serie("faixa_minima", "10% dos dias abaixo", hora["inferior"]),
            serie("faixa_maxima", "10% dos dias acima", hora["superior"]),
            serie("pld", "PLD, mediana da hora", hora_do_pld["mediana"]),
        ], recorte="SE/CO", linhas=piso),
        "razao-de-captura-por-mes": grafico("preço capturado sobre o PLD médio", doze, "calculado", "CCEE e ONS", "preco-capturado", eixo_de_meses, [
            serie("solar", "solar", razoes["solar"]), serie("eolica", "eólica", razoes["eolica"]),
        ], recorte=destaque, linhas=[linha("media", "média", 1)]),
        "horas-no-piso-por-mes": grafico("% das horas", doze, "calculado", "CCEE", "cmo-e-pld", eixo_de_meses, [
            serie("horas_no_piso", "horas com PLD no piso", por_mes(horas_no_piso, s.pld["SE"], s.limites, dia)),
        ], recorte="SE/CO"),
        "cmo-na-mesma-janela": grafico("R$/MWh", trinta, "calculado", "ONS", "cmo-contra-ano-anterior", [nome_da_janela(a, dia) for a in cada_ano.index], [serie("cmo", "CMO médio", cada_ano)], recorte="SE/CO"),
        "volatilidade": grafico("R$/MWh", ano, "calculado", "ONS", "volatilidade", eixo_do_ano, [
            serie("atual", "volatilidade de 30 dias", desvio.reindex(faixa.index)),
            serie("minimo", "mínima da data", faixa["minimo"]),
            serie("mediana", "mediana da data", faixa["mediana"]),
            serie("maximo", "máxima da data", faixa["maximo"]),
        ], recorte="SE/CO"),
    }
    for sub, (nome, final) in NOMES.items():
        cmo = s.cmo[sub]
        recente, publicado = janela(cmo, dia), janela(s.cmo_publicado[sub], dia)
        g[f"cmo-submercado-{final}"] = grafico("R$/MWh", trinta, "calculado", "ONS", "cmo-e-pld", _EIXO_DE_HORAS, [serie("cmo", "CMO médio da hora", por_hora(recente)["media"])], recorte=nome, linhas=piso)
        g[f"mapa-de-calor-{final}"] = grafico("R$/MWh", trinta, "calculado", "ONS", "mapa-de-calor", eixo_de_30, [serie(f"h{h:02d}", f"{h}h", publicado[h]) for h in HORAS], recorte=nome, linhas=piso)
        g[f"ponta-e-vale-{final}"] = grafico("R$/MWh", trinta, "calculado", "ONS", "ponta-vale", eixo_de_30, [serie("diferenca", "hora mais cara menos a mais barata", ponta_menos_vale(recente))], recorte=nome)
        g[f"permanencia-{final}"] = grafico("R$/MWh", ano, "calculado", "ONS", "curva-de-permanencia", [f"{p}%" for p in range(101)], [serie("cmo", "CMO superado em cada parcela das horas", permanencia(janela(cmo, dia, 365)))], recorte=nome)
        if sub != "SE":
            horas = descolamento_por_mes(cmo, se, dia)["horas"]
            g[f"descolamento-{final}"] = grafico("horas por mês", doze, "calculado", "ONS", "descolamento", eixo_de_meses, [serie("horas", "horas com diferença acima de R$ 1/MWh", [None if pd.isna(h) else int(h) for h in horas])], recorte=f"{nome} contra SE/CO")
        g[f"cmo-12-meses-{final}"] = grafico("R$/MWh", ano, "calculado", "ONS", "cmo-e-ear", eixo_do_ano, [serie("cmo", "CMO médio do dia", medio_por_dia(janela(cmo, dia, 365)))], recorte=nome)
        g[f"armazenamento-12-meses-{final}"] = grafico("%", ano, "publicado", "ONS", "cmo-e-ear", eixo_do_ano, [serie("armazenamento", "energia armazenada", armazenamento[sub].reindex(faixa.index))], recorte=nome)
    return g


def montar(ctx: pagina.Contexto) -> dict:
    """O arquivo do painel Preço."""
    dia = ctx.dia_da_pagina(CONJUNTOS)
    s = carregar(ctx.raiz)
    valores.exigir(valores.pld_por_hora(s.pld, s.limites))
    ear, _ = hidrologia.armazenamento(leitura.ler("ons/ear-diario", desde=dia.year - 1, raiz=ctx.raiz))
    return pagina.arquivo("preco", ctx, dia, CONJUNTOS, _indicadores(s, dia), _graficos(s, ear, dia))
