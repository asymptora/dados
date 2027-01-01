"""A regra de completude: dias em que uma fonte publicou menos do que devia.

É a única regra de completude do projeto. A tabela de qualidade (qualidade.py),
a situação das fontes (situacao.py) e o comando `conferencia` usam a mesma. Só
lê: nunca grava e nunca usa a rede. Ver docs/notas/conferencia-e-balanco.md.

Por dia, em horário de Brasília:

- Ausência: uma grandeza sem nenhuma linha no dia é suspeita quando algum dos
  dias vizinhos tem linhas dela. Vale para a carga, o CMO, o PLD, a energia
  armazenada e a afluência de cada subsistema, para o intercâmbio, para cada
  fonte de geração no SIN e, quando só um subsistema falta, para a fonte nele.
  Nuclear com linha de valor 0 é parada real (28 e 29/10/2023, 15/11/2023), não
  ausência.
- Nível: térmica, hidráulica (soma do SIN) e carga de cada subsistema são
  suspeitas abaixo de 40% da mediana dos vizinhos. A MMGD é suspeita abaixo de
  10% dessa mediana. Eólica e solar não têm regra de nível: têm dias fracos de
  verdade (16 dias abaixo de 40% entre 2023 e 2026, nenhum deles incompleto).
- Horas: um dia com linhas em menos de 24 horas é suspeito (o Brasil não tem
  horário de verão desde 2019; nenhum dia das séries tem outra contagem). Uma
  hora de intercâmbio conta quando tem os quatro pares.
- Balanço: a carga e a soma da geração do SIN, com a MMGD, diferem em mais de
  5.000 MWmed em alguma hora. Um dos dois está errado, e não se sabe qual. O dia
  que já tem falta de carga ou de geração não ganha esta marca também. Vale desde
  29/04/2023, quando a carga passou a incluir a MMGD.
- Vizinhos: os dias com a grandeza presente na janela de 15 dias centrada no
  dia (até 7 antes e 7 depois, sem o próprio dia). Sem vizinhos, não há juízo.

Os cortes não entram: um dia sem nenhum corte é possível (481 dias na eólica
desde 2021). A falta que dá para ver neles é a do arquivo do mês, que
qualidade.py confere no manifesto.
"""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

from . import ccee, saida
from .fontes import SUBSISTEMAS
from .series import CARGA_HORARIA, CMO_HORARIO, EAR_DIARIO, ENA_DIARIO, GERACAO_HORARIA, INTERCAMBIO_HORARIO, Serie

RAIO = 7  # dias de cada lado: janela de 15 dias
HORAS_DO_DIA = 24
PARES = 4  # ligações entre subsistemas, uma linha por hora cada
FRACAO_NIVEL = 0.40
FRACAO_MMGD = 0.10
#: No balanço do próprio ONS (`balanco-energia-subsistema`), a geração menos a carga do SIN é o
#: intercâmbio internacional: ver docs/notas/conferencia-e-balanco.md. Em 1.341 dias, de 29/04/2023 a
#: 29/12/2026, a maior diferença numa hora foi de 3.291 MWmed (08/02/2024). Em 25/12/2026, com a carga
#: errada, de 49.187.
LIMITE_BALANCO = 5_000.0
#: O primeiro dia em que a carga do ONS inclui a MMGD. Antes, as duas somas não são comparáveis.
INICIO_BALANCO = date(2023, 4, 29)
NIVEL = {"termica": FRACAO_NIVEL, "hidraulica": FRACAO_NIVEL, "mmgd": FRACAO_MMGD}

#: A grandeza da marca de balanço: é das duas, e fica no conjunto da carga.
CARGA_E_GERACAO = "carga e geracao"


@dataclass(frozen=True)
class Suspeita:
    dia: date
    grandeza: str  # "geracao termica", "carga N", "cmo SE"
    motivo: str  # "ausente", "horas", "nivel" ou "balanco"
    horas: int  # horas com linha no dia; no balanço, as horas acima do limite
    valor: float | None  # média do dia em MWmed (None quando ausente); no balanço, a maior diferença
    mediana_vizinhos: float | None

    def como_dict(self) -> dict:
        return {
            "dia": self.dia.isoformat(),
            "grandeza": self.grandeza,
            "motivo": self.motivo,
            "horas": self.horas,
            "valor": None if self.valor is None else round(self.valor, 1),
            "mediana_vizinhos": None if self.mediana_vizinhos is None else round(self.mediana_vizinhos, 1),
        }


@dataclass(frozen=True)
class Diario:
    """Uma grandeza por dia: soma dos valores, horas com linha e o limiar de nível (None: sem regra de nível)."""

    grandeza: str
    soma: dict[date, float]
    horas: dict[date, int]
    nivel: float | None
    horas_do_dia: int = HORAS_DO_DIA  # 1 nas séries diárias


def _vizinhos(dia: date, dias: dict[date, float]) -> list[float]:
    return [dias[d] for k in range(-RAIO, RAIO + 1) if k and (d := dia + timedelta(days=k)) in dias]


def suspeitas_de(serie_diaria: Diario, primeiro: date, ultimo: date) -> list[Suspeita]:
    """Dias suspeitos de uma grandeza entre primeiro e ultimo (inclusive)."""
    media = {d: s / serie_diaria.horas[d] for d, s in serie_diaria.soma.items()}
    saida_: list[Suspeita] = []
    dia = primeiro
    while dia <= ultimo:
        vizinhos = _vizinhos(dia, media)
        if dia not in media:
            if vizinhos:
                saida_.append(Suspeita(dia, serie_diaria.grandeza, "ausente", 0, None, statistics.median(vizinhos)))
        elif serie_diaria.horas[dia] < serie_diaria.horas_do_dia:
            mediana = statistics.median(vizinhos) if vizinhos else None
            saida_.append(Suspeita(dia, serie_diaria.grandeza, "horas", serie_diaria.horas[dia], media[dia], mediana))
        elif serie_diaria.nivel is not None and vizinhos:
            mediana = statistics.median(vizinhos)
            if mediana > 0 and media[dia] < serie_diaria.nivel * mediana:
                saida_.append(Suspeita(dia, serie_diaria.grandeza, "nivel", serie_diaria.horas[dia], media[dia], mediana))
        dia += timedelta(days=1)
    return saida_


def _diario(grandeza: str, linhas, nivel: float | None, horas_do_dia: int = HORAS_DO_DIA) -> Diario:
    soma: dict[date, float] = defaultdict(float)
    horas: dict[date, set] = defaultdict(set)
    for instante, valor in linhas:
        d = instante.date() if isinstance(instante, datetime) else instante
        soma[d] += valor
        horas[d].add(instante)
    return Diario(grandeza, dict(soma), {d: len(h) for d, h in horas.items()}, nivel, horas_do_dia)


@dataclass
class Linhas:
    """As linhas das séries conferidas; uma série vazia não é conferida."""

    carga: list[dict] = field(default_factory=list)
    geracao: list[dict] = field(default_factory=list)
    cmo: list[dict] = field(default_factory=list)
    pld: list[dict] = field(default_factory=list)
    ear: list[dict] = field(default_factory=list)
    ena: list[dict] = field(default_factory=list)
    intercambio: list[dict] = field(default_factory=list)


def diarios(l: Linhas) -> list[Diario]:
    """As grandezas conferidas, menos a geração por subsistema.

    Geração: soma do SIN por fonte; a média do dia divide pelas horas em que a
    fonte tem linha em algum subsistema. As outras, por subsistema.
    """
    por_fonte: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    for x in l.geracao:
        por_fonte[x["fonte"]][x["instante"]] += x["geracao_mwmed"]
    saida_ = [_diario(f"geracao {f}", v.items(), NIVEL.get(f)) for f, v in sorted(por_fonte.items())]
    for nome, linhas, tempo, coluna, nivel, horas in (
        ("carga", l.carga, "instante", "carga_mwmed", FRACAO_NIVEL, HORAS_DO_DIA),
        ("cmo", l.cmo, "instante", "cmo_rs_mwh", None, HORAS_DO_DIA),
        ("pld", l.pld, "instante", "pld_rs_mwh", None, HORAS_DO_DIA),
        ("ear", l.ear, "data", "ear_percentual", None, 1),
        ("ena", l.ena, "data", "ena_bruta_mwmed", None, 1),
    ):
        por_sub: dict[str, list] = defaultdict(list)
        for x in linhas:
            if x[coluna] is not None:
                por_sub[x["subsistema"]].append((x[tempo], x[coluna]))
        saida_ += [_diario(f"{nome} {s}", por_sub[s], nivel, horas) for s in SUBSISTEMAS]
    pares: dict[datetime, int] = defaultdict(int)
    for x in l.intercambio:
        pares[x["instante"]] += x["verificado_mwmed"] is not None
    saida_.append(_diario("intercambio", ((h, float(n)) for h, n in pares.items() if n >= PARES), None))
    return [d for d in saida_ if d.soma]


def _por_subsistema(geracao: list[dict]) -> list[Diario]:
    grupos: dict[tuple[str, str], list] = defaultdict(list)
    for x in geracao:
        grupos[x["fonte"], x["subsistema"]].append((x["instante"], x["geracao_mwmed"]))
    return [_diario(f"geracao {f} {s}", v, None) for (f, s), v in sorted(grupos.items())]


def balanco(l: Linhas, ignorar: set[date]) -> list[Suspeita]:
    """Dias em que a carga e a geração do SIN não fecham, nas horas em que as duas existem."""
    carga: dict[datetime, float] = defaultdict(float)
    geracao: dict[datetime, float] = defaultdict(float)
    for x in l.carga:
        carga[x["instante"]] += x["carga_mwmed"]
    for x in l.geracao:
        geracao[x["instante"]] += x["geracao_mwmed"]
    acima: dict[date, list[float]] = defaultdict(list)
    for h in carga.keys() & geracao.keys():
        diferenca, dia = abs(carga[h] - geracao[h]), h.date()
        if diferenca > LIMITE_BALANCO and dia >= INICIO_BALANCO and dia not in ignorar:
            acima[dia].append(diferenca)
    return [Suspeita(d, CARGA_E_GERACAO, "balanco", len(v), max(v), None) for d, v in acima.items()]


def suspeitas(l: Linhas, desde: date | None = None, ate: date | None = None) -> list[Suspeita]:
    """Todos os dias suspeitos, entre `desde` e `ate`.

    Cada grandeza é conferida do seu primeiro dia até o último dia da série a
    que pertence (geração, carga, CMO...): uma fonte que falta justamente no
    último dia publicado também aparece.
    """
    todos = diarios(l)
    ultimo_da_serie: dict[str, date] = {}
    for d in todos:
        serie = d.grandeza.split()[0]
        ultimo_da_serie[serie] = max(ultimo_da_serie.get(serie, date.min), max(d.soma))

    def de(d: Diario) -> list[Suspeita]:
        primeiro, ultimo = min(d.soma), ultimo_da_serie[d.grandeza.split()[0]]
        return suspeitas_de(d, max(primeiro, desde) if desde else primeiro, min(ultimo, ate) if ate else ultimo)

    resultado = [x for d in todos for x in de(d)]
    # A falta no SIN já diz que a fonte falta em todos os subsistemas.
    no_sin = {(x.dia, x.grandeza) for x in resultado if x.motivo != "nivel"}
    for d in _por_subsistema(l.geracao):
        resultado += [x for x in de(d) if (x.dia, d.grandeza.rsplit(" ", 1)[0]) not in no_sin]
    # Com uma parcela faltando, a soma não fecha por isso, e a falta já está marcada.
    com_falta = {x.dia for x in resultado if x.motivo in ("ausente", "horas") and x.grandeza.split()[0] in ("carga", "geracao")}
    resultado += [x for x in balanco(l, com_falta) if (not desde or x.dia >= desde) and (not ate or x.dia <= ate)]
    return sorted(resultado, key=lambda s: (s.dia, s.grandeza))


def faltas_da_geracao(geracao: list[dict], fontes: tuple[str, ...]) -> dict[tuple[date, str, str], str]:
    """(dia, fonte, subsistema) -> motivo, para as fontes que faltam ou vêm parciais."""
    faltas = {}
    for x in suspeitas(Linhas(geracao=geracao)):
        _, fonte, *sub = x.grandeza.split()
        if fonte in fontes:
            faltas |= {(x.dia, fonte, s): x.motivo for s in (sub or SUBSISTEMAS)}
    return faltas


def ler_linhas(raiz: Path, anos: Iterable[int] | None = None) -> Linhas:
    """As séries gravadas em raiz; todos os anos, ou só os pedidos."""

    def ler(serie: Serie) -> list[dict]:
        return [x for ano in saida.anos_gravados(raiz / serie.pasta) if anos is None or ano in anos for x in saida.ler(raiz, serie, ano)]

    return Linhas(
        ler(CARGA_HORARIA), ler(GERACAO_HORARIA), ler(CMO_HORARIO), ccee.ler(raiz, anos), ler(EAR_DIARIO), ler(ENA_DIARIO), ler(INTERCAMBIO_HORARIO)
    )


def relatorio(raiz: Path, desde: date | None = None) -> dict:
    """Lê as séries gravadas em raiz e devolve o relatório da conferência."""
    lista = suspeitas(ler_linhas(raiz), desde)
    return {
        "regra": {"janela_dias": 2 * RAIO + 1, "fracao_nivel": FRACAO_NIVEL, "fracao_mmgd": FRACAO_MMGD, "limite_balanco_mwmed": LIMITE_BALANCO},
        "desde": desde.isoformat() if desde else None,
        "suspeitas": [s.como_dict() for s in lista],
    }


def descricao(s: dict) -> str:
    if s["motivo"] == "ausente":
        return f"{s['grandeza']} sem linhas"
    if s["motivo"] == "horas":
        return f"{s['grandeza']} com {s['horas']} h"
    if s["motivo"] == "balanco":
        return f"{s['grandeza']} com diferença de até {s['valor']:.0f} MWmed em {s['horas']} h"
    return f"{s['grandeza']} {s['valor']:.0f} contra {s['mediana_vizinhos']:.0f} ({s['valor'] / s['mediana_vizinhos']:.0%})"


def texto(rel: dict) -> str:
    """Um dia por linha; o CMO ausente nos quatro subsistemas vira uma só entrada."""
    por_dia: dict[str, list[dict]] = defaultdict(list)
    for s in rel["suspeitas"]:
        por_dia[s["dia"]].append(s)
    linhas = [f"Dias suspeitos: {len(por_dia)}" + (f" (desde {rel['desde']})" if rel["desde"] else "")]
    for dia, lista in sorted(por_dia.items()):
        cmo_ausente = [s for s in lista if s["grandeza"].startswith("cmo ") and s["motivo"] == "ausente"]
        partes = ["cmo sem linhas"] if len(cmo_ausente) == len(SUBSISTEMAS) else [descricao(s) for s in cmo_ausente]
        partes += [descricao(s) for s in lista if s not in cmo_ausente]
        linhas.append(f"  {dia}  " + "; ".join(partes))
    return "\n".join(linhas)


def gravar_json(rel: dict, destino: Path) -> None:
    destino.write_text(json.dumps(rel, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
