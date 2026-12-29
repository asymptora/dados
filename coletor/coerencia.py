"""Valores que a fonte publicou e que não combinam com os dias vizinhos nem entre si.

Completam os limites fixos de qualidade.py. Cada regra foi medida na base inteira: o
limite fica entre o maior desvio de um dado bom e o menor de um erro. Estão em
docs/notas/valores-suspeitos.md, com o que cada uma não pega.

Só marca: o valor da fonte não muda. As contas de indicadores/ leem a marca.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import median
from typing import Iterable

#: Reservatório: pontos percentuais acima, ou abaixo, da mediana dos dias de cada lado.
#: O maior desvio bom é de 3,8 pontos (S, 01/09/2023); os três dias de erro, de 8,3 ou mais.
EAR_PONTOS, EAR_DIAS = 5.0, 7
#: Média de longo termo (MLT) tirada da energia e do percentual, contra a dos dias vizinhos.
#: Só muda na virada do mês; a maior mudança boa é de 2,1 vezes (N).
MLT_VEZES, MLT_DIAS = 3.0, 2
#: Energia afluente contra a mediana dos dias de cada lado. A maior cheia boa é de 1,8 vez.
ENA_VEZES, ENA_DIAS = 5.0, 3
#: Hora de geração eólica ou solar contra o maior pico dos dias de cada lado. Em conjuntos com
#: pico acima do mínimo, o maior desvio bom é de 1,45 vez (eólica no N, 30/04/2026).
PICO_VEZES, PICO_DIAS, PICO_MINIMO = 3.0, 7, 50.0
FONTES_DO_PICO = ("eolica", "solar")

FORA_DO_NIVEL = "fora do nível dos dias vizinhos"
NAO_CONFEREM = "energia e percentual não conferem"
ACIMA_DO_PICO = "acima do pico dos dias vizinhos"


@dataclass(frozen=True)
class Incoerente:
    tempo: date | datetime  # o dia, ou a hora na geração
    grandeza: str  # "ear NE", "ena S", "geracao solar NE"
    motivo: str
    valor: float
    referencia: float

    @property
    def dia(self) -> date:
        return self.tempo.date() if isinstance(self.tempo, datetime) else self.tempo


def _lados(dia: date, valores: dict[date, float], alcance: int) -> tuple[list[float], list[float]]:
    """Os valores dos dias de antes e dos de depois, até `alcance` de cada lado."""
    antes, depois = ([valores[d] for k in range(1, alcance + 1) if (d := dia + sentido * timedelta(days=k)) in valores] for sentido in (-1, 1))
    return antes, depois


def _por_sub(linhas: Iterable[dict], *colunas: str) -> dict[str, dict[date, tuple]]:
    saida: dict[str, dict[date, tuple]] = defaultdict(dict)
    for l in linhas:
        if all(l[c] is not None for c in colunas):
            saida[l["subsistema"]][l["data"]] = tuple(l[c] for c in colunas)
    return saida


def reservatorio(ear: list[dict]) -> list[Incoerente]:
    """O nível que salta e volta. Uma cheia sobe e fica; a regra pede os dois lados."""
    achados = []
    for sub, dias in _por_sub(ear, "ear_percentual").items():
        nivel = {d: v for d, (v,) in dias.items()}
        for d, v in nivel.items():
            antes, depois = _lados(d, nivel, EAR_DIAS)
            if not antes or not depois:
                continue
            a, b = v - median(antes), v - median(depois)
            if min(a, b) > EAR_PONTOS or max(a, b) < -EAR_PONTOS:
                achados.append(Incoerente(d, f"ear {sub}", FORA_DO_NIVEL, v, median(antes + depois)))
    return achados


def afluencia(ena: list[dict]) -> list[Incoerente]:
    """O ONS publica a afluência em MWmed e em % da MLT: uma confere a outra."""
    achados = []
    for sub, dias in _por_sub(ena, "ena_bruta_mwmed", "ena_bruta_percentual_mlt").items():
        energia = {d: e for d, (e, _) in dias.items()}
        mlt = {d: 100 * e / p for d, (e, p) in dias.items() if e > 0 and p > 0}
        for d, e in energia.items():
            vizinhas = [m for lado in _lados(d, mlt, MLT_DIAS) for m in lado]
            if vizinhas and not min(vizinhas) / MLT_VEZES <= mlt.get(d, 0.0) <= max(vizinhas) * MLT_VEZES:
                achados.append(Incoerente(d, f"ena {sub}", NAO_CONFEREM, mlt.get(d, 0.0), median(vizinhas)))
                continue
            # As duas colunas podem errar juntas. Sem os dias de depois, pode ser cheia.
            antes, depois = _lados(d, energia, ENA_DIAS)
            if not antes or not depois:
                continue
            medianas = median(antes), median(depois)
            if all(e > ENA_VEZES * m for m in medianas) or all(e < m / ENA_VEZES for m in medianas):
                achados.append(Incoerente(d, f"ena {sub}", FORA_DO_NIVEL, e, median(antes + depois)))
    return achados


def geracao(linhas: list[dict]) -> list[Incoerente]:
    """A hora eólica ou solar muito acima do que o submercado gerou nos dias de cada lado."""
    por_grupo: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for l in linhas:
        if l["fonte"] in FONTES_DO_PICO and l["geracao_mwmed"] is not None:
            por_grupo[l["fonte"], l["subsistema"]].append(l)
    achados = []
    for (fonte, sub), do_grupo in por_grupo.items():
        pico: dict[date, float] = {}
        for l in do_grupo:
            d = l["instante"].date()
            pico[d] = max(l["geracao_mwmed"], pico.get(d, 0.0))
        limite: dict[date, float] = {}
        for d, p in pico.items():
            antes, depois = _lados(d, pico, PICO_DIAS)
            maior = max(antes + depois, default=0.0)
            if antes and depois and maior >= PICO_MINIMO and p > PICO_VEZES * maior:
                limite[d] = maior
        for l in do_grupo:
            maior = limite.get(l["instante"].date())
            if maior and l["geracao_mwmed"] > PICO_VEZES * maior:
                achados.append(Incoerente(l["instante"], f"geracao {fonte} {sub}", ACIMA_DO_PICO, l["geracao_mwmed"], maior))
    return achados


def incoerentes(ear: list[dict], ena: list[dict], geracao_: list[dict]) -> list[Incoerente]:
    return reservatorio(ear) + afluencia(ena) + geracao(geracao_)
