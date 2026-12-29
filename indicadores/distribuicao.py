"""Indicadores de distribuição: DEC e FEC contra o limite e geração distribuída, da ANEEL.

DEC é quantas horas, em média, cada consumidor ficou sem energia no período; FEC,
quantas vezes. A ANEEL apura os dois por conjunto de unidades consumidoras e fixa um
limite anual para cada conjunto (Prodist, Módulo 8, itens 176 e 209 a 212). Interrupção
de menos de 3 minutos, em situação de emergência, em dia crítico ou de origem externa à
distribuição não entra (itens 177 e 187).

A série já vem por estado e mês. Os 12 meses são juntados pela regra do Prodist (itens 203 e
204): cada estado, em cada mês, pesa pelos consumidores que tinha. Não é a média simples
dos estados, nem a soma dos meses.

Os 12 meses mais recentes e os anos civis completos não se misturam. A parcela de
consumidores acima do limite só existe para o ano completo.

Nenhuma distribuidora é identificada. As regras e os limites de cada conta estão em
docs/notas/distribuicao.md.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from indicadores import leitura, pagina
from indicadores.pagina import grafico, indicador, linha, serie

CONTINUIDADE = "indicadores-coletivos-de-continuidade-dec-e-fec"
GERACAO = "relacao-de-empreendimentos-de-geracao-distribuida"
CONJUNTOS = (CONTINUIDADE, GERACAO)

BRASIL = "Brasil"
REGIOES = ("Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul")
ESTADOS = 27
MESES = 12
#: Fonte da geração distribuída e nome para a tela, na ordem da tabela.
FONTES = {"solar": "solar", "termica": "térmica", "hidraulica": "hidráulica", "eolica": "eólica", "outras": "outras"}

#: Coluna da série e nome da medida. O apurado sai dos meses; o resto, da linha do período.
_APURADOS = {"dec_horas": "dec", "fec_interrupcoes": "fec"}
_LIMITES = {"dec_limite_horas": "limite_dec", "fec_limite_interrupcoes": "limite_fec"}
_ACIMA = {"consumidores_acima_dec": "acima_dec", "consumidores_acima_fec": "acima_fec"}
MEDIDAS = ("consumidores", "dec", "limite_dec", "fec", "limite_fec", *_ACIMA.values())


@dataclass(frozen=True)
class Series:
    #: Uma linha por período e estado: mês, ano civil e os 12 meses mais recentes.
    continuidade: pd.DataFrame
    #: Uma linha por mês, estado e fonte.
    geracao: pd.DataFrame


def carregar(raiz: Path = leitura.RAIZ) -> Series:
    return Series(leitura.ler("aneel/continuidade-uf", raiz=raiz), leitura.ler("aneel/gd-uf-fonte", raiz=raiz))


# ---------------------------------------------------------------- períodos


def janela(continuidade: pd.DataFrame) -> str:
    """Os 12 meses mais recentes, "AAAA-MM/AAAA-MM"."""
    janelas = continuidade.periodo[continuidade.periodo.str.contains("/")]
    if janelas.empty:
        raise ValueError("a série de continuidade não tem a janela de 12 meses")
    return max(janelas, key=lambda p: p.split("/")[1])


def meses_do_periodo(periodo: str) -> list[str]:
    """Os meses AAAA-MM de um ano ("2025") ou de uma janela ("2025-08/2026-07")."""
    inicio, fim = periodo.split("/") if "/" in periodo else (f"{periodo}-01", f"{periodo}-12")
    return [str(mes) for mes in pd.period_range(inicio, fim, freq="M")]


def _completo(estados: pd.DataFrame, quantos: int) -> bool:
    return len(estados) == quantos and bool((estados.meses == MESES).all())


def anos_da_serie(continuidade: pd.DataFrame) -> list[str]:
    """Do primeiro ao último ano civil com os 12 meses dos 27 estados. Ano incompleto no meio continua na lista."""
    anuais = continuidade[continuidade.periodo.str.fullmatch(r"\d{4}")]
    completos = [int(ano) for ano, estados in anuais.groupby("periodo") if _completo(estados, ESTADOS)]
    if not completos:
        raise ValueError("a série de continuidade não tem ano completo")
    return [str(ano) for ano in range(min(completos), max(completos) + 1)]


def _dias(inicio: str, fim: str) -> dict:
    """Do primeiro dia do mês `inicio` ao último do mês `fim`, os dois AAAA-MM."""
    ano, mes = map(int, fim.split("-"))
    return {"inicio": f"{inicio}-01", "fim": str(date(ano, mes, calendar.monthrange(ano, mes)[1]))}


# ---------------------------------------------------------------- DEC e FEC


def _resumo(estados: pd.DataFrame, mensal: pd.DataFrame, quantos: int) -> dict[str, float | None]:
    """As medidas de um grupo de estados. Faltando um estado, um mês ou um valor, fica vazia.

    `estados` tem a linha do período de cada estado; `mensal`, as dos meses dele.
    """
    if estados.uf.duplicated().any():
        raise ValueError("estado repetido no mesmo período")
    inteiro = _completo(estados, quantos) and len(mensal) == quantos * MESES
    pesos = estados.consumidores
    total = pesos.sum(skipna=False)

    def apurado(coluna: str) -> float | None:
        # Prodist, equações 41 a 46: o total do mês vezes os consumidores dele, somado nos
        # meses, sobre a média mensal de consumidores.
        soma = (mensal[coluna] * mensal.consumidores).sum(skipna=False)
        return None if not inteiro or pd.isna(soma) else float(soma / (mensal.consumidores.sum() / MESES))

    def limite(coluna: str) -> float | None:
        soma = (estados[coluna] * pesos).sum(skipna=False)
        return None if not inteiro or pd.isna(soma) else float(soma / total)

    def parcela(coluna: str) -> float | None:
        soma = estados[coluna].sum(skipna=False)
        return None if not inteiro or pd.isna(soma) else float(100 * soma / total)

    return (
        {"consumidores": float(total) if inteiro and pd.notna(total) else None}
        | {nome: apurado(coluna) for coluna, nome in _APURADOS.items()}
        | {nome: limite(coluna) for coluna, nome in _LIMITES.items()}
        | {nome: parcela(coluna) for coluna, nome in _ACIMA.items()}
    )


def _linhas(continuidade: pd.DataFrame, periodo: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """As linhas do período e as dos meses dele, em ordem de estado."""
    ordenada = continuidade.sort_values("uf", kind="stable")
    return ordenada[ordenada.periodo == periodo], ordenada[ordenada.periodo.isin(meses_do_periodo(periodo))]


def do_brasil(continuidade: pd.DataFrame, periodo: str) -> dict[str, float | None]:
    """DEC, FEC, limites e parcelas acima do limite no Brasil. Só com os 27 estados."""
    return _resumo(*_linhas(continuidade, periodo), ESTADOS)


def por_regiao(continuidade: pd.DataFrame, periodo: str) -> pd.DataFrame:
    """As mesmas medidas, uma linha por região. Só com todos os estados da região."""
    do_periodo, mensal = _linhas(continuidade, periodo)
    estados = continuidade.groupby("regiao").uf.nunique()
    linhas = [_resumo(do_periodo[do_periodo.regiao == r], mensal[mensal.regiao == r], estados[r]) for r in REGIOES]
    return pd.DataFrame(linhas, index=REGIOES, columns=MEDIDAS, dtype=float)


def por_estado(continuidade: pd.DataFrame, periodo: str) -> pd.DataFrame:
    """As mesmas medidas, uma linha por estado, em ordem alfabética."""
    do_periodo, mensal = _linhas(continuidade, periodo)
    ufs = sorted(do_periodo.uf.unique())
    linhas = [_resumo(do_periodo[do_periodo.uf == uf], mensal[mensal.uf == uf], 1) for uf in ufs]
    return pd.DataFrame(linhas, index=ufs, columns=MEDIDAS, dtype=float)


def dec_do_limite(estados: pd.DataFrame) -> pd.Series:
    """DEC em % do limite do próprio estado, do maior ao menor. No empate, ordem alfabética."""
    return (100 * estados.dec / estados.limite_dec).sort_values(ascending=False, kind="stable")


# ---------------------------------------------------------------- geração distribuída


def geracao_por_estado(geracao: pd.DataFrame) -> tuple[str, pd.DataFrame]:
    """O mês mais recente e, por estado, empreendimentos, MW de cada fonte e total.

    A relação da ANEEL traz todos os empreendimentos ativos: fonte sem linha no estado é zero.
    """
    mes = geracao.periodo.max()
    linhas = geracao[geracao.periodo == mes]
    if novas := set(linhas.fonte) - set(FONTES):
        raise ValueError(f"fonte de geração distribuída desconhecida: {', '.join(sorted(novas))}")
    potencia = linhas.pivot(index="uf", columns="fonte", values="potencia_kw").reindex(columns=list(FONTES)).fillna(0) / 1000
    potencia.insert(0, "empreendimentos", linhas.groupby("uf").empreendimentos.sum())
    potencia["total"] = potencia[list(FONTES)].sum(axis=1)
    return mes, potencia.sort_index()


# ---------------------------------------------------------------- a página

DEC_E_FEC = "dec-e-fec"
SEM_OS_12_MESES = "falta algum estado ou algum dos 12 meses"


def _com_limite(bloco: dict, limite: float | None) -> dict:
    return bloco if limite is None else bloco | {"limite": pagina.numero(limite)}


def _indicadores(continuidade: pd.DataFrame) -> dict:
    periodo = janela(continuidade)
    doze_meses = _dias(*periodo.split("/"))
    brasil = do_brasil(continuidade, periodo)
    ano = anos_da_serie(continuidade)[-1]
    estados = dec_do_limite(por_estado(continuidade, periodo)).dropna()
    # O maior percentual. Acima de 100, o estado já passou do limite.
    perto = ("estados", None) if estados.empty else next(estados.items())

    def bloco(recorte: str, valor, unidade: str, datas: dict) -> dict:
        return indicador(valor, unidade, datas, "calculado", "ANEEL", DEC_E_FEC, recorte=recorte, motivo=SEM_OS_12_MESES)

    return {
        "dec": _com_limite(bloco(BRASIL, brasil["dec"], "horas", doze_meses), brasil["limite_dec"]),
        "fec": _com_limite(bloco(BRASIL, brasil["fec"], "interrupções", doze_meses), brasil["limite_fec"]),
        "consumidores_acima_do_limite": bloco(f"{BRASIL}, em conjuntos acima do limite de DEC", do_brasil(continuidade, ano)["acima_dec"], "% dos consumidores", _dias(f"{ano}-01", f"{ano}-12")),
        "estado_mais_perto_do_limite": _com_limite(bloco(*perto, "% do limite de DEC", doze_meses), 100),
    }


def _graficos(continuidade: pd.DataFrame) -> dict:
    periodo = janela(continuidade)
    estados = dec_do_limite(por_estado(continuidade, periodo))
    anos = anos_da_serie(continuidade)
    por_ano = [do_brasil(continuidade, ano) for ano in anos]
    datas = _dias(f"{anos[0]}-01", f"{anos[-1]}-12")
    return {
        "dec-por-estado": grafico("% do limite de DEC", _dias(*periodo.split("/")), "calculado", "ANEEL", DEC_E_FEC, estados.index, [
            serie("dec_do_limite", "DEC sobre o limite do estado", estados, SEM_OS_12_MESES),
        ], linhas=[linha("limite", "limite", 100)]),
        "dec-e-limite-por-ano": grafico("horas por consumidor", datas, "calculado", "ANEEL", DEC_E_FEC, anos, [
            serie("dec", "DEC", [a["dec"] for a in por_ano], SEM_OS_12_MESES),
            serie("limite", "limite", [a["limite_dec"] for a in por_ano], SEM_OS_12_MESES),
        ], recorte=BRASIL),
        "consumidores-acima-por-ano": grafico("% dos consumidores", datas, "calculado", "ANEEL", DEC_E_FEC, anos, [
            serie("acima_do_limite", "em conjuntos acima do limite de DEC", [a["acima_dec"] for a in por_ano], SEM_OS_12_MESES),
        ], recorte=BRASIL),
    }


def _tabela(periodo: dict, etiqueta: str, metodo: str, colunas: list[tuple], linhas: list[list]) -> dict:
    return {
        "periodo": periodo,
        "etiqueta": etiqueta,
        "fonte": "ANEEL",
        "metodo": metodo,
        "colunas": [dict(zip(("id", "rotulo", "unidade"), c)) for c in colunas],
        "linhas": linhas,
    }


def _inteiro(v: float) -> int | None:
    return None if pd.isna(v) else round(v)


def _tabelas(s: Series) -> dict:
    periodo, ano = janela(s.continuidade), anos_da_serie(s.continuidade)[-1]
    estados = por_estado(s.continuidade, periodo)
    acima = por_estado(s.continuidade, ano).acima_dec.reindex(estados.index)
    mes, geracao = geracao_por_estado(s.geracao)
    return {
        "continuidade-por-estado": _tabela(_dias(*periodo.split("/")), "calculado", DEC_E_FEC, [
            ("uf", "estado", None), ("consumidores", "consumidores", "consumidores"),
            ("dec", "DEC", "horas"), ("limite_dec", "limite de DEC", "horas"),
            ("fec", "FEC", "interrupções"), ("limite_fec", "limite de FEC", "interrupções"),
            ("acima_do_limite_dec", f"em conjuntos acima do limite de DEC, em {ano}", "% dos consumidores"),
        ], [[uf, _inteiro(e.consumidores), *(pagina.numero(e[c]) for c in ("dec", "limite_dec", "fec", "limite_fec")), pagina.numero(acima[uf])] for uf, e in estados.iterrows()]),
        "geracao-distribuida": _tabela(_dias(mes, mes), "publicado", "geracao-distribuida", [
            ("uf", "estado", None), ("empreendimentos", "empreendimentos", "empreendimentos"),
            *((fonte, nome, "MW") for fonte, nome in FONTES.items()), ("total", "total", "MW"),
        ], [[uf, _inteiro(g.empreendimentos), *(pagina.numero(g[c]) for c in (*FONTES, "total"))] for uf, g in geracao.iterrows()]),
    }


def montar(ctx: pagina.Contexto) -> dict:
    """O arquivo do painel Distribuição.

    É sempre o mais recente: a série guarda uma janela de 12 meses e um mês de geração
    distribuída, então o dia pedido na montagem não vale aqui.
    """
    s = carregar(ctx.raiz)
    # O último dia que os dois conjuntos cobrem.
    fins = (_dias(m, m)["fim"] for m in (janela(s.continuidade).split("/")[1], s.geracao.periodo.max()))
    return pagina.arquivo("distribuicao", ctx, date.fromisoformat(min(fins)), CONJUNTOS, _indicadores(s.continuidade), _graficos(s.continuidade), _tabelas(s))
