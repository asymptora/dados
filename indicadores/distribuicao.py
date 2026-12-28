"""Indicadores de distribuição: DEC e FEC contra o limite e geração distribuída, da ANEEL.

DEC é quantas horas, em média, cada consumidor ficou sem energia no período; FEC,
quantas vezes. A ANEEL apura os dois por conjunto de unidades consumidoras e fixa um
limite anual para cada conjunto (Prodist, Módulo 8, itens 176 e 209 a 212). Interrupção
de menos de 3 minutos, em situação de emergência, em dia crítico ou de origem externa à
distribuição não entra (itens 177 e 187).

A série já vem por estado. Aqui, regiões e Brasil são a média dos estados ponderada pelos
consumidores, e não a média simples.

Os 12 meses mais recentes e os anos civis completos não se misturam. A parcela de
consumidores acima do limite só existe para o ano completo.

Nenhuma distribuidora é identificada.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from indicadores import leitura

REGIOES = ("Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul")
ESTADOS = 27
MESES = 12
#: Fonte da geração distribuída e nome para a tela, na ordem da tabela.
FONTES = {"solar": "solar", "termica": "térmica", "hidraulica": "hidráulica", "eolica": "eólica", "outras": "outras"}

#: Coluna da série e nome da medida.
_MEDIAS = {"dec_horas": "dec", "dec_limite_horas": "limite_dec", "fec_interrupcoes": "fec", "fec_limite_interrupcoes": "limite_fec"}
_ACIMA = {"consumidores_acima_dec": "acima_dec", "consumidores_acima_fec": "acima_fec"}
MEDIDAS = ("consumidores", *_MEDIAS.values(), *_ACIMA.values())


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


def _completo(estados: pd.DataFrame, quantos: int) -> bool:
    return len(estados) == quantos and bool((estados.meses == MESES).all())


def anos_da_serie(continuidade: pd.DataFrame) -> list[str]:
    """Do primeiro ao último ano civil com os 12 meses dos 27 estados. Ano incompleto no meio continua na lista."""
    anuais = continuidade[continuidade.periodo.str.fullmatch(r"\d{4}")]
    completos = [int(ano) for ano, estados in anuais.groupby("periodo") if _completo(estados, ESTADOS)]
    if not completos:
        raise ValueError("a série de continuidade não tem ano completo")
    return [str(ano) for ano in range(min(completos), max(completos) + 1)]


# ---------------------------------------------------------------- DEC e FEC


def _resumo(estados: pd.DataFrame, quantos: int) -> dict[str, float | None]:
    """As medidas de um grupo de estados. Faltando um estado, um mês ou um valor, fica vazia."""
    if estados.uf.duplicated().any():
        raise ValueError("estado repetido no mesmo período")
    inteiro = _completo(estados, quantos)
    pesos = estados.consumidores
    total = pesos.sum(skipna=False)

    def media(coluna: str) -> float | None:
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


def do_brasil(continuidade: pd.DataFrame, periodo: str) -> dict[str, float | None]:
    """DEC, FEC, limites e parcelas acima do limite no Brasil. Só com os 27 estados."""
    return _resumo(continuidade[continuidade.periodo == periodo], ESTADOS)


def por_regiao(continuidade: pd.DataFrame, periodo: str) -> pd.DataFrame:
    """As mesmas medidas, uma linha por região. Só com todos os estados da região."""
    do_periodo = continuidade[continuidade.periodo == periodo]
    estados = continuidade.groupby("regiao").uf.nunique()
    return pd.DataFrame([_resumo(do_periodo[do_periodo.regiao == r], estados[r]) for r in REGIOES], index=REGIOES, columns=MEDIDAS, dtype=float)


def por_estado(continuidade: pd.DataFrame, periodo: str) -> pd.DataFrame:
    """As mesmas medidas, uma linha por estado, em ordem alfabética."""
    do_periodo = continuidade[continuidade.periodo == periodo].sort_values("uf")
    return pd.DataFrame([_resumo(linhas, 1) for _, linhas in do_periodo.groupby("uf")], index=sorted(do_periodo.uf.unique()), columns=MEDIDAS, dtype=float)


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
