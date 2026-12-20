"""Conferência das séries gravadas: dias em que uma fonte do ONS veio incompleta.

Só lê. Nunca grava em series/, estado/ ou manifesto/, nunca usa a rede, e
nenhum workflow chama este módulo. O relatório é para leitura humana; ver
docs/notas/conferencia-e-balanco.md.

Regra de completude, por dia (horário de Brasília):

- Ausência: uma grandeza sem nenhuma linha no dia é suspeita quando algum dos
  dias vizinhos tem linhas dela. Vale para cada fonte de geração (soma do SIN),
  para a carga de cada subsistema e para o CMO de cada subsistema. Nuclear com
  linha de valor 0 é parada real (28 e 29/10/2023, 15/11/2023), não ausência.
- Nível: térmica, hidráulica (soma do SIN) e carga de cada subsistema são
  suspeitas abaixo de 40% da mediana dos vizinhos. A MMGD é suspeita abaixo de
  10% dessa mediana. Eólica e solar não têm regra de nível: têm dias fracos de
  verdade (16 dias abaixo de 40% entre 2023 e 2026, nenhum deles incompleto).
- Horas: um dia com linhas em menos de 24 horas é suspeito (o Brasil não tem
  horário de verão desde 2019; nenhum dia das séries tem outra contagem).
- Vizinhos: os dias com a grandeza presente na janela de 15 dias centrada no
  dia (até 7 antes e 7 depois, sem o próprio dia). Sem vizinhos, não há juízo.
"""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from . import saida
from .fontes import SUBSISTEMAS
from .series import CARGA_HORARIA, CMO_HORARIO, GERACAO_HORARIA, Serie

RAIO = 7  # dias de cada lado: janela de 15 dias
HORAS_DO_DIA = 24
FRACAO_NIVEL = 0.40
FRACAO_MMGD = 0.10
NIVEL = {"termica": FRACAO_NIVEL, "hidraulica": FRACAO_NIVEL, "mmgd": FRACAO_MMGD}


@dataclass(frozen=True)
class Suspeita:
    dia: date
    grandeza: str  # "geracao termica", "carga N", "cmo SE"
    motivo: str  # "ausente", "horas" ou "nivel"
    horas: int  # horas com linha no dia
    valor: float | None  # média do dia em MWmed (None quando ausente)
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
        elif serie_diaria.horas[dia] < HORAS_DO_DIA:
            mediana = statistics.median(vizinhos) if vizinhos else None
            saida_.append(Suspeita(dia, serie_diaria.grandeza, "horas", serie_diaria.horas[dia], media[dia], mediana))
        elif serie_diaria.nivel is not None and vizinhos:
            mediana = statistics.median(vizinhos)
            if mediana > 0 and media[dia] < serie_diaria.nivel * mediana:
                saida_.append(Suspeita(dia, serie_diaria.grandeza, "nivel", serie_diaria.horas[dia], media[dia], mediana))
        dia += timedelta(days=1)
    return saida_


def _diario(grandeza: str, linhas, nivel: float | None) -> Diario:
    soma: dict[date, float] = defaultdict(float)
    horas: dict[date, set] = defaultdict(set)
    for instante, valor in linhas:
        d = instante.date()
        soma[d] += valor
        horas[d].add(instante)
    return Diario(grandeza, dict(soma), {d: len(h) for d, h in horas.items()}, nivel)


def diarios(carga: list[dict], geracao: list[dict], cmo: list[dict]) -> list[Diario]:
    """As grandezas conferidas, a partir das linhas lidas com saida.ler.

    Geração: soma do SIN por fonte; a média do dia divide pelas horas em que a
    fonte tem linha em algum subsistema. Carga e CMO: por subsistema.
    """
    por_fonte: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    for l in geracao:
        por_fonte[l["fonte"]][l["instante"]] += l["geracao_mwmed"]
    saida_ = [_diario(f"geracao {f}", v.items(), NIVEL.get(f)) for f, v in sorted(por_fonte.items())]
    for s in SUBSISTEMAS:
        saida_.append(_diario(f"carga {s}", ((l["instante"], l["carga_mwmed"]) for l in carga if l["subsistema"] == s), FRACAO_NIVEL))
    for s in SUBSISTEMAS:
        saida_.append(_diario(f"cmo {s}", ((l["instante"], l["cmo_rs_mwh"]) for l in cmo if l["subsistema"] == s and l["cmo_rs_mwh"] is not None), None))
    return saida_


def suspeitas(carga: list[dict], geracao: list[dict], cmo: list[dict], desde: date | None = None) -> list[Suspeita]:
    """Todos os dias suspeitos.

    Cada grandeza é conferida do seu primeiro dia até o último dia da série a
    que pertence (geração, carga ou CMO): uma fonte que falta justamente no
    último dia publicado também aparece.
    """
    todos = [d for d in diarios(carga, geracao, cmo) if d.soma]
    ultimo_da_serie: dict[str, date] = {}
    for d in todos:
        serie = d.grandeza.split()[0]
        ultimo_da_serie[serie] = max(ultimo_da_serie.get(serie, date.min), max(d.soma))
    resultado: list[Suspeita] = []
    for d in todos:
        primeiro = min(d.soma)
        resultado += suspeitas_de(d, max(primeiro, desde) if desde else primeiro, ultimo_da_serie[d.grandeza.split()[0]])
    return sorted(resultado, key=lambda s: (s.dia, s.grandeza))


def _ler_todas(raiz: Path, serie: Serie) -> list[dict]:
    pasta = saida.caminho(raiz, serie, 2000, "csv").parent
    linhas: list[dict] = []
    for arquivo in sorted(pasta.glob("*.csv")):
        linhas += saida.ler(raiz, serie, int(arquivo.stem))
    return linhas


def relatorio(raiz: Path, desde: date | None = None) -> dict:
    """Lê as séries gravadas em raiz e devolve o relatório da conferência."""
    lista = suspeitas(_ler_todas(raiz, CARGA_HORARIA), _ler_todas(raiz, GERACAO_HORARIA), _ler_todas(raiz, CMO_HORARIO), desde)
    return {
        "regra": {"janela_dias": 2 * RAIO + 1, "fracao_nivel": FRACAO_NIVEL, "fracao_mmgd": FRACAO_MMGD},
        "desde": desde.isoformat() if desde else None,
        "suspeitas": [s.como_dict() for s in lista],
    }


def _descricao(s: dict) -> str:
    if s["motivo"] == "ausente":
        return f"{s['grandeza']} sem linhas"
    if s["motivo"] == "horas":
        return f"{s['grandeza']} com {s['horas']} h"
    return f"{s['grandeza']} {s['valor']:.0f} contra {s['mediana_vizinhos']:.0f} ({s['valor'] / s['mediana_vizinhos']:.0%})"


def texto(rel: dict) -> str:
    """Um dia por linha; o CMO ausente nos quatro subsistemas vira uma só entrada."""
    por_dia: dict[str, list[dict]] = defaultdict(list)
    for s in rel["suspeitas"]:
        por_dia[s["dia"]].append(s)
    linhas = [f"Dias suspeitos: {len(por_dia)}" + (f" (desde {rel['desde']})" if rel["desde"] else "")]
    for dia, lista in sorted(por_dia.items()):
        cmo_ausente = [s for s in lista if s["grandeza"].startswith("cmo ") and s["motivo"] == "ausente"]
        partes = ["cmo sem linhas"] if len(cmo_ausente) == len(SUBSISTEMAS) else [_descricao(s) for s in cmo_ausente]
        partes += [_descricao(s) for s in lista if s not in cmo_ausente]
        linhas.append(f"  {dia}  " + "; ".join(partes))
    return "\n".join(linhas)


def gravar_json(rel: dict, destino: Path) -> None:
    destino.write_text(json.dumps(rel, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
