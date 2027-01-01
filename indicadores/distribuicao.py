"""Indicadores de distribuição: DEC e FEC contra o limite e geração distribuída, da ANEEL.

DEC é quantas horas, em média, cada consumidor ficou sem energia no período; FEC,
quantas vezes. A ANEEL apura os dois por conjunto de unidades consumidoras e fixa um
limite anual para cada conjunto (Prodist, Módulo 8, itens 176 e 209 a 212). Interrupção
de menos de 3 minutos, em situação de emergência, em dia crítico ou de origem externa à
distribuição não entra (itens 177 e 187).

A série já traz o ano e os 12 meses de cada estado, pela regra do Prodist (itens 202 e 204) e
com a proteção contra consumidores errados da fonte. Aqui os estados são juntados com o
peso dos consumidores de cada um, que é a mesma regra. Não é a média simples dos estados.
Os meses não são somados: a linha do mês traz os consumidores publicados, com o erro.

Os 12 meses mais recentes e os anos civis completos não se misturam. A parcela de
consumidores acima do limite só existe para o ano completo.

Nenhuma distribuidora é identificada. As regras e os limites de cada conta estão em
docs/notas/distribuicao.md.
"""

from __future__ import annotations

import calendar
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from indicadores import leitura, pagina
from indicadores.pagina import grafico, indicador, linha, serie

CONTINUIDADE = "indicadores-coletivos-de-continuidade-dec-e-fec"
GERACAO = "relacao-de-empreendimentos-de-geracao-distribuida"
CONJUNTOS = (CONTINUIDADE, GERACAO)
ARQUIVO_DA_GERACAO = "empreendimento-geracao-distribuida.parquet"

BRASIL = "Brasil"
REGIOES = ("Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul")
ESTADOS = 27
#: Desde a 1.1, as tabelas por região e por ano, a parcela acima do limite de FEC e a qualidade.
VERSAO = "1.1"
MESES = 12
#: Fonte da geração distribuída e nome para a tela, na ordem da tabela.
FONTES = {"solar": "solar", "termica": "térmica", "hidraulica": "hidráulica", "eolica": "eólica", "outras": "outras"}

#: Coluna da série e nome da medida.
_MEDIAS = {"dec_horas": "dec", "fec_interrupcoes": "fec", "dec_limite_horas": "limite_dec", "fec_limite_interrupcoes": "limite_fec"}
_ACIMA = {"consumidores_acima_dec": "acima_dec", "consumidores_acima_fec": "acima_fec"}
MEDIDAS = ("consumidores", "dec", "limite_dec", "fec", "limite_fec", *_ACIMA.values())


@dataclass(frozen=True)
class Series:
    #: Uma linha por período e estado: mês, ano civil e os 12 meses mais recentes.
    continuidade: pd.DataFrame
    #: Uma linha por mês, estado e fonte.
    geracao: pd.DataFrame
    #: O dia em que a coleta recebeu o arquivo da geração distribuída.
    recebido: date


def carregar(raiz: Path = leitura.RAIZ) -> Series:
    arquivos = json.loads((raiz / "estado" / "distribuicao.json").read_text(encoding="utf-8"))["arquivos"]
    recebido = date.fromisoformat(arquivos[ARQUIVO_DA_GERACAO]["coletado_em"][:10])
    return Series(leitura.ler("aneel/continuidade-uf", raiz=raiz), leitura.ler("aneel/gd-uf-fonte", raiz=raiz), recebido)


# ---------------------------------------------------------------- períodos


def janela(continuidade: pd.DataFrame) -> str:
    """Os 12 meses mais recentes, "AAAA-MM/AAAA-MM"."""
    janelas = continuidade.periodo[continuidade.periodo.str.contains("/")]
    if janelas.empty:
        raise ValueError("a série de continuidade não tem a janela de 12 meses")
    return max(janelas, key=lambda p: p.split("/")[1])


def _completo(estados: pd.DataFrame, quantos: int) -> bool:
    return len(estados) == quantos and bool((estados.meses == MESES).all())


def anos_da_serie(continuidade: pd.DataFrame) -> list[str]:
    """Do primeiro ao último ano civil com os 12 meses dos 26 estados e do Distrito Federal. Ano incompleto no meio continua na lista."""
    anuais = continuidade[continuidade.periodo.str.fullmatch(r"\d{4}")]
    completos = [int(ano) for ano, estados in anuais.groupby("periodo") if _completo(estados, ESTADOS)]
    if not completos:
        raise ValueError("a série de continuidade não tem ano completo")
    return [str(ano) for ano in range(min(completos), max(completos) + 1)]


def _dias(inicio: str, fim: str) -> dict:
    """Do primeiro dia do mês `inicio` ao último do mês `fim`, os dois AAAA-MM."""
    ano, mes = map(int, fim.split("-"))
    return {"inicio": f"{inicio}-01", "fim": str(date(ano, mes, calendar.monthrange(ano, mes)[1]))}


def ate_o_arquivo(mes: str, recebido: date) -> dict:
    """O mês da geração distribuída, até o dia em que o arquivo chegou quando ele ainda não tinha acabado.

    O arquivo só tem o que a ANEEL tinha publicado até ali.
    """
    dias = _dias(mes, mes)
    return dias | {"fim": min(dias["fim"], str(recebido))}


# ---------------------------------------------------------------- DEC e FEC


def _resumo(estados: pd.DataFrame, quantos: int) -> dict[str, float | None]:
    """As medidas de um grupo de estados, das linhas do período. Faltando um estado, um mês ou um valor, fica vazia."""
    if estados.uf.duplicated().any():
        raise ValueError("estado repetido no mesmo período")
    inteiro = _completo(estados, quantos)
    pesos = estados.consumidores
    total = pesos.sum(skipna=False)

    def media(coluna: str) -> float | None:
        # `consumidores` é a média mensal do estado. DEC vezes ela dá as horas de consumidor do
        # período, e a soma delas sobre a soma das médias é a conta do item 204.
        soma = (estados[coluna] * pesos).sum(skipna=False)
        return None if not inteiro or pd.isna(soma) else float(soma / total)

    def parcela(coluna: str) -> float | None:
        soma = estados[coluna].sum(skipna=False)
        return None if not inteiro or pd.isna(soma) else float(100 * soma / total)

    return (
        {"consumidores": float(total) if inteiro and pd.notna(total) else None}
        | {nome: media(coluna) for coluna, nome in _MEDIAS.items()}
        | {nome: parcela(coluna) for coluna, nome in _ACIMA.items()}
    )


def _linhas(continuidade: pd.DataFrame, periodo: str) -> pd.DataFrame:
    """As linhas do período, em ordem de estado."""
    return continuidade[continuidade.periodo == periodo].sort_values("uf", kind="stable")


def do_brasil(continuidade: pd.DataFrame, periodo: str) -> dict[str, float | None]:
    """DEC, FEC, limites e parcelas acima do limite no Brasil. Só com os 26 estados e o Distrito Federal."""
    return _resumo(_linhas(continuidade, periodo), ESTADOS)


def por_regiao(continuidade: pd.DataFrame, periodo: str) -> pd.DataFrame:
    """As mesmas medidas, uma linha por região. Só com todos os estados da região."""
    do_periodo = _linhas(continuidade, periodo)
    estados = continuidade.groupby("regiao").uf.nunique()
    linhas = [_resumo(do_periodo[do_periodo.regiao == r], estados[r]) for r in REGIOES]
    return pd.DataFrame(linhas, index=REGIOES, columns=MEDIDAS, dtype=float)


def por_estado(continuidade: pd.DataFrame, periodo: str) -> pd.DataFrame:
    """As mesmas medidas, uma linha por estado, em ordem alfabética."""
    do_periodo = _linhas(continuidade, periodo)
    ufs = sorted(do_periodo.uf.unique())
    linhas = [_resumo(do_periodo[do_periodo.uf == uf], 1) for uf in ufs]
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


#: DEC, FEC e limites, na ordem das tabelas.
_COLUNAS = [("dec", "DEC", "horas"), ("limite_dec", "limite de DEC", "horas"), ("fec", "FEC", "interrupções"), ("limite_fec", "limite de FEC", "interrupções")]


def _acima(quando: str = "") -> list[tuple]:
    return [(f"acima_do_limite_{i.lower()}", f"em conjuntos acima do limite de {i}{quando}", "% dos consumidores") for i in ("DEC", "FEC")]


def _valores(medidas, *nomes: str) -> list:
    return [pagina.numero(medidas[n]) for n in nomes]


def _tabelas(s: Series) -> dict:
    periodo, anos = janela(s.continuidade), anos_da_serie(s.continuidade)
    doze_meses, ano = _dias(*periodo.split("/")), anos[-1]
    medias = [c for c, *_ in _COLUNAS]
    consumidores = ("consumidores", "consumidores", "consumidores")
    do_periodo = _linhas(s.continuidade, periodo).set_index("uf")
    estados = por_estado(s.continuidade, periodo)
    acima = por_estado(s.continuidade, ano).reindex(estados.index)
    brasil = do_brasil(s.continuidade, periodo)
    regioes = [*por_regiao(s.continuidade, periodo).iterrows(), (BRASIL, brasil)]
    por_ano = [(a, do_brasil(s.continuidade, a)) for a in anos]

    mes, geracao = geracao_por_estado(s.geracao)
    do_arquivo = ate_o_arquivo(mes, s.recebido)
    regiao = s.geracao.drop_duplicates("uf").set_index("uf").regiao
    somas = geracao.groupby(regiao).sum().reindex(REGIOES)
    das_regioes = [*somas.iterrows(), (BRASIL, geracao.sum())]
    da_geracao = [("empreendimentos", "empreendimentos", "empreendimentos"), *((fonte, nome, "MW") for fonte, nome in FONTES.items()), ("total", "total", "MW")]

    def potencias(g) -> list:
        return [_inteiro(g.empreendimentos), *_valores(g, *FONTES, "total")]

    return {
        "continuidade-por-estado": _tabela(doze_meses, "calculado", DEC_E_FEC, [
            ("uf", "estado", None), consumidores, *_COLUNAS, *_acima(f", em {ano}"), ("regiao", "região", None), ("qualidade", "qualidade do dado", None),
        ], [
            [uf, _inteiro(e.consumidores), *_valores(e, *medias), *_valores(acima.loc[uf], *_ACIMA.values()), do_periodo.regiao[uf], do_periodo.qualidade[uf]]
            for uf, e in estados.iterrows()
        ]),
        "continuidade-por-regiao": _tabela(doze_meses, "calculado", DEC_E_FEC, [("regiao", "região", None), consumidores, *_COLUNAS], [
            [nome, _inteiro(r["consumidores"]), *_valores(r, *medias)] for nome, r in regioes
        ]),
        "continuidade-por-ano": _tabela(_dias(f"{anos[0]}-01", f"{ano}-12"), "calculado", DEC_E_FEC, [("ano", "ano", None), *_COLUNAS, *_acima()], [
            [a, *_valores(b, *medias, *_ACIMA.values())] for a, b in por_ano
        ]),
        "geracao-distribuida": _tabela(do_arquivo, "calculado", "geracao-distribuida", [("uf", "estado", None), *da_geracao, ("regiao", "região", None)], [
            [uf, *potencias(g), regiao[uf]] for uf, g in geracao.iterrows()
        ]),
        "geracao-distribuida-por-regiao": _tabela(do_arquivo, "calculado", "geracao-distribuida", [("regiao", "região", None), *da_geracao], [
            [nome, *potencias(g)] for nome, g in das_regioes
        ]),
    }


def montar(ctx: pagina.Contexto) -> dict:
    """O arquivo do painel Distribuição.

    É sempre o mais recente: a série guarda uma janela de 12 meses e um mês de geração
    distribuída, então o dia pedido na montagem não vale aqui.
    """
    s = carregar(ctx.raiz)
    # O último dia que os dois conjuntos cobrem.
    da_continuidade = janela(s.continuidade).split("/")[1]
    fins = (_dias(da_continuidade, da_continuidade)["fim"], ate_o_arquivo(s.geracao.periodo.max(), s.recebido)["fim"])
    return pagina.arquivo("distribuicao", ctx, date.fromisoformat(min(fins)), CONJUNTOS, _indicadores(s.continuidade), _graficos(s.continuidade), _tabelas(s)) | {"versao_do_esquema": VERSAO}
