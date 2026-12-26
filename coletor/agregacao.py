"""Agregação das linhas da fonte (já validadas) nas séries de series.py.

Cada função recebe as linhas lidas por esquema.validar e devolve linhas da
série, com valores Python (datetime, date, float, int, str).

As somas usam math.fsum, que dá o mesmo resultado em qualquer ordem das
parcelas. O ONS regrava alguns arquivos com as mesmas linhas em outra ordem, e
uma soma feita em sequência muda na última casa quando a ordem muda.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timedelta

from .fontes import SUBSISTEMAS

INICIO_CARGA_LIQUIDA = datetime(2023, 4, 29)
_UMA_HORA = timedelta(hours=1)

_FONTE_POR_TIPO = {
    "HIDROELÉTRICA": "hidraulica",
    "TÉRMICA": "termica",
    "NUCLEAR": "nuclear",
    "EOLIELÉTRICA": "eolica",
    "FOTOVOLTAICA": "solar",
}


def _hora(instante: datetime) -> datetime:
    return instante.replace(minute=0, second=0, microsecond=0)


def cmo_horario(linhas: list[dict]) -> list[dict]:
    grupos: dict[tuple, list[float]] = defaultdict(list)
    for linha in linhas:
        if linha["val_cmo"] is None:
            continue
        grupos[(_hora(linha["din_instante"]), linha["id_subsistema"])].append(linha["val_cmo"])
    return [
        {"instante": h, "subsistema": s, "cmo_rs_mwh": math.fsum(v) / len(v), "meias_horas": len(v)}
        for (h, s), v in grupos.items()
    ]


def carga_horaria(linhas: list[dict]) -> list[dict]:
    return [
        {"instante": l["din_instante"], "subsistema": l["id_subsistema"], "carga_mwmed": l["val_cargaenergiahomwmed"]}
        for l in linhas
        if l["val_cargaenergiahomwmed"] is not None
    ]


def fonte_da_usina(linha: dict) -> str:
    if "MMGD" in linha["cod_modalidadeoperacao"].upper():
        return "mmgd"
    return _FONTE_POR_TIPO[linha["nom_tipousina"]]


def geracao_horaria(linhas: list[dict]) -> list[dict]:
    parcelas: dict[tuple, list[float]] = defaultdict(list)
    for linha in linhas:
        if linha["val_geracao"] is None:
            continue
        parcelas[(linha["din_instante"], linha["id_subsistema"], fonte_da_usina(linha))].append(linha["val_geracao"])
    return [
        {"instante": i, "subsistema": s, "fonte": fo, "geracao_mwmed": math.fsum(v)} for (i, s, fo), v in parcelas.items()
    ]


def _energia(linha: dict) -> float:
    # GNRa em MWmed numa meia hora: energia = GNRa × 0,5 h.
    return (linha["val_geracaonaorealizadaapurada"] or 0.0) * 0.5


def cortes_usina_diario(linhas: list[dict], fonte: str) -> list[dict]:
    energia: dict[tuple, list[float]] = defaultdict(list)
    minutos: dict[tuple, int] = defaultdict(int)
    for linha in linhas:
        if not linha["cod_razaorestricao"]:
            continue
        chave = (
            linha["din_instante"].date(),
            fonte,
            linha["id_subsistema"],
            linha["id_estado"],
            linha["nom_usina"],
            linha["id_ons"],
            linha["ceg"],
            linha["cod_razaorestricao"],
            linha["cod_origemrestricao"],
        )
        energia[chave].append(_energia(linha))
        minutos[chave] += linha["num_minutos_restricao"] or 0
    nomes = ("data", "fonte", "subsistema", "uf", "usina", "id_ons", "ceg", "razao", "origem")
    return [
        dict(zip(nomes, chave), energia_nao_gerada_mwh=math.fsum(valores), minutos_restricao=minutos[chave])
        for chave, valores in energia.items()
    ]


def cortes_horario(linhas: list[dict], fonte: str) -> list[dict]:
    energia: dict[tuple, list[float]] = defaultdict(list)
    for linha in linhas:
        if not linha["cod_razaorestricao"]:
            continue
        chave = (_hora(linha["din_instante"]), linha["id_subsistema"], fonte, linha["cod_razaorestricao"])
        energia[chave].append(_energia(linha))
    return [
        {"instante": i, "subsistema": s, "fonte": fo, "razao": r, "energia_nao_gerada_mwh": math.fsum(v)}
        for (i, s, fo, r), v in energia.items()
    ]


def ear_diario(linhas: list[dict]) -> list[dict]:
    return [
        {
            "data": l["ear_data"],
            "subsistema": l["id_subsistema"],
            "ear_max_mwmes": l["ear_max_subsistema"],
            "ear_mwmes": l["ear_verif_subsistema_mwmes"],
            "ear_percentual": l["ear_verif_subsistema_percentual"],
        }
        for l in linhas
    ]


def ena_diario(linhas: list[dict]) -> list[dict]:
    return [
        {
            "data": l["ena_data"],
            "subsistema": l["id_subsistema"],
            "ena_bruta_mwmed": l["ena_bruta_regiao_mwmed"],
            "ena_bruta_percentual_mlt": l["ena_bruta_regiao_percentualmlt"],
            "ena_armazenavel_mwmed": l["ena_armazenavel_regiao_mwmed"],
            "ena_armazenavel_percentual_mlt": l["ena_armazenavel_regiao_percentualmlt"],
        }
        for l in linhas
    ]


def intercambio_horario(linhas: list[dict]) -> list[dict]:
    return [
        {
            "instante": l["din_instante"],
            "origem": l["id_subsistema_origem"],
            "destino": l["id_subsistema_destino"],
            "verificado_mwmed": l["val_intercambiomwmed"],
            "programado_mwmed": l["val_intercambioprogmwmed"],
        }
        for l in linhas
    ]


def carga_liquida(carga: list[dict], geracao: list[dict]) -> list[dict]:
    """Carga líquida e rampa por subsistema e no SIN (método em series.py).

    Uma hora entra só quando há carga e alguma geração do subsistema; uma fonte
    sem linha naquela hora conta como zero.
    """
    gerado: dict[tuple, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for linha in geracao:
        gerado[(linha["instante"], linha["subsistema"])][linha["fonte"]] += linha["geracao_mwmed"]

    por_hora: dict[datetime, dict[str, dict]] = defaultdict(dict)
    for linha in carga:
        instante, subsistema = linha["instante"], linha["subsistema"]
        if instante < INICIO_CARGA_LIQUIDA or (instante, subsistema) not in gerado:
            continue
        fontes = gerado[(instante, subsistema)]
        valores = {
            "carga_mwmed": linha["carga_mwmed"],
            "eolica_mwmed": fontes.get("eolica", 0.0),
            "solar_mwmed": fontes.get("solar", 0.0),
            "mmgd_mwmed": fontes.get("mmgd", 0.0),
        }
        valores["carga_liquida_mwmed"] = (
            valores["carga_mwmed"] - valores["eolica_mwmed"] - valores["solar_mwmed"] - valores["mmgd_mwmed"]
        )
        por_hora[instante][subsistema] = valores

    for instante, subsistemas in por_hora.items():
        if all(s in subsistemas for s in SUBSISTEMAS):
            subsistemas["SIN"] = {
                chave: sum(subsistemas[s][chave] for s in SUBSISTEMAS)
                for chave in ("carga_mwmed", "eolica_mwmed", "solar_mwmed", "mmgd_mwmed", "carga_liquida_mwmed")
            }

    resultado = []
    for instante, subsistemas in por_hora.items():
        anterior = por_hora.get(instante - _UMA_HORA, {})
        for subsistema, valores in subsistemas.items():
            rampa = None
            if subsistema in anterior:
                rampa = valores["carga_liquida_mwmed"] - anterior[subsistema]["carga_liquida_mwmed"]
            resultado.append({"instante": instante, "subsistema": subsistema, **valores, "rampa_mw_h": rampa})
    return resultado
