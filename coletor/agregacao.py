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
from datetime import date, datetime, timedelta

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


def _energia_final(linha: dict) -> float | None:
    """GNRaf × 0,5 h, ou None quando a fonte não a publicou e não dá para saber.

    A referência final nunca passa da referência inicial. Com a GNRa zero, a
    GNRaf que não veio também é zero.
    """
    final = linha["val_geracaonaorealizadaapuradafinal"]
    if final is None:
        return 0.0 if linha["val_geracaonaorealizadaapurada"] == 0 else None
    return final * 0.5


#: Primeiro dia em que a GNRaf do ONS segue a regra atual (RO-AO.BR.13, revisão 08).
REGRA_ATUAL = datetime(2025, 8, 1)
#: Mês em que o ONS publicou parte das linhas sem o teto da disponibilidade (docs/notas/parcela-cortada.md).
SEM_TETO = (2026, 9)
#: Tolerância da geração abaixo do limite: 5% do limite ou 5 MW, o que for menor (item 4.13, revisão 09).
TOLERANCIA_RELATIVA, TOLERANCIA_MW = 0.05, 5.0
#: Em binário, uma diferença igual à tolerância pode passar dela na última casa.
FOLGA = 1e-9


def _energia_pela_regra_atual(linha: dict) -> float | None:
    """GNRaf × 0,5 h com a mesma regra em todo o período, ou None se falta algum valor.

    Desde 01/08/2025 é a do ONS, menos em 09/2026. Antes, a referência final ia a zero
    quando a usina gerava abaixo do limite além da tolerância; aqui ela é refeita pelo
    item 5.2.2.10 da revisão 09, que desconta só a diferença até o limite.
    """
    quando = linha["din_instante"]
    if quando >= REGRA_ATUAL and (quando.year, quando.month) != SEM_TETO:
        return _energia_final(linha)
    geracao, limite = linha["val_geracao"], linha["val_geracaolimitada"]
    disponibilidade, referencia = linha["val_disponibilidade"], linha["val_geracaoreferencia"]
    if None in (geracao, limite, disponibilidade, referencia):
        return None
    final = min(referencia, disponibilidade)
    abaixo = limite - geracao
    if abaixo > 0 and abaixo > min(TOLERANCIA_RELATIVA * limite, TOLERANCIA_MW) + FOLGA:
        final -= abaixo
    return max(final - geracao, 0.0) * 0.5


def _somar(valores: list[float | None]) -> float | None:
    """A soma, ou None se falta alguma parcela: uma soma parcial pareceria inteira."""
    return None if None in valores else math.fsum(valores)


def cortes_usina_diario(linhas: list[dict], fonte: str) -> list[dict]:
    energia: dict[tuple, list[float]] = defaultdict(list)
    final: dict[tuple, list[float | None]] = defaultdict(list)
    atual: dict[tuple, list[float | None]] = defaultdict(list)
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
        final[chave].append(_energia_final(linha))
        atual[chave].append(_energia_pela_regra_atual(linha))
        minutos[chave] += linha["num_minutos_restricao"] or 0
    nomes = ("data", "fonte", "subsistema", "uf", "usina", "id_ons", "ceg", "razao", "origem")
    return [
        dict(zip(nomes, chave), energia_nao_gerada_mwh=math.fsum(valores), energia_nao_gerada_final_mwh=_somar(final[chave]), energia_nao_gerada_regra_atual_mwh=_somar(atual[chave]), minutos_restricao=minutos[chave])
        for chave, valores in energia.items()
    ]


def cortes_horario(linhas: list[dict], fonte: str) -> list[dict]:
    energia: dict[tuple, list[float]] = defaultdict(list)
    final: dict[tuple, list[float | None]] = defaultdict(list)
    atual: dict[tuple, list[float | None]] = defaultdict(list)
    for linha in linhas:
        if not linha["cod_razaorestricao"]:
            continue
        chave = (_hora(linha["din_instante"]), linha["id_subsistema"], fonte, linha["cod_razaorestricao"])
        energia[chave].append(_energia(linha))
        final[chave].append(_energia_final(linha))
        atual[chave].append(_energia_pela_regra_atual(linha))
    nomes = ("instante", "subsistema", "fonte", "razao")
    return [
        dict(zip(nomes, chave), energia_nao_gerada_mwh=math.fsum(v), energia_nao_gerada_final_mwh=_somar(final[chave]), energia_nao_gerada_regra_atual_mwh=_somar(atual[chave]))
        for chave, v in energia.items()
    ]


def geracao_apurada_horaria(linhas: list[dict], fonte: str) -> list[dict]:
    """Geração verificada das usinas em que o ONS apura restrição, com ou sem corte na hora."""
    energia: dict[tuple, list[float | None]] = defaultdict(list)
    for linha in linhas:
        geracao = linha["val_geracao"]
        energia[_hora(linha["din_instante"]), linha["id_subsistema"]].append(None if geracao is None else geracao * 0.5)
    return [
        {"instante": i, "subsistema": s, "fonte": fonte, "geracao_verificada_mwh": _somar(v)}
        for (i, s), v in energia.items()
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


PARCELAS = ("eolica", "solar", "mmgd")


def carga_liquida(carga: list[dict], geracao: list[dict], faltas: dict[tuple[date, str, str], str] | None = None) -> list[dict]:
    """Carga líquida e rampa por subsistema e no SIN (método em series.py).

    Uma hora entra só quando há carga e alguma geração do subsistema. `faltas`
    diz em que dias uma parcela veio ausente ou parcial, por (dia, fonte,
    subsistema), com o motivo de conferencia.py. Nessas horas a parcela não vale
    zero: a carga líquida e a rampa ficam vazias. Uma fonte sem linha fora das
    faltas conta como zero, porque o subsistema não a tem.
    """
    faltas = faltas or {}
    gerado: dict[tuple, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for linha in geracao:
        gerado[(linha["instante"], linha["subsistema"])][linha["fonte"]] += linha["geracao_mwmed"]

    def subtrair(a: float | None, b: float | None) -> float | None:
        return None if a is None or b is None else a - b

    por_hora: dict[datetime, dict[str, dict]] = defaultdict(dict)
    for linha in carga:
        instante, subsistema = linha["instante"], linha["subsistema"]
        if instante < INICIO_CARGA_LIQUIDA or (instante, subsistema) not in gerado:
            continue
        fontes = gerado[(instante, subsistema)]
        valores = {"carga_mwmed": linha["carga_mwmed"]}
        liquida: float | None = linha["carga_mwmed"]
        for fonte in PARCELAS:
            motivo = faltas.get((instante.date(), fonte, subsistema))
            # O valor da fonte fica na coluna dela, mesmo quando é parcial.
            valores[f"{fonte}_mwmed"] = fontes.get(fonte, None if motivo else 0.0)
            falta = motivo in ("ausente", "nivel") or (motivo == "horas" and fonte not in fontes)
            liquida = subtrair(liquida, None if falta else valores[f"{fonte}_mwmed"])
        valores["carga_liquida_mwmed"] = liquida
        por_hora[instante][subsistema] = valores

    colunas = ("carga_mwmed", *(f"{fonte}_mwmed" for fonte in PARCELAS), "carga_liquida_mwmed")
    for subsistemas in por_hora.values():
        if all(s in subsistemas for s in SUBSISTEMAS):
            somas = {}
            for coluna in colunas:
                parcelas = [subsistemas[s][coluna] for s in SUBSISTEMAS]
                somas[coluna] = None if None in parcelas else sum(parcelas)
            subsistemas["SIN"] = somas

    resultado = []
    for instante, subsistemas in por_hora.items():
        anterior = por_hora.get(instante - _UMA_HORA, {})
        for subsistema, valores in subsistemas.items():
            antes = anterior.get(subsistema, {}).get("carga_liquida_mwmed")
            resultado.append({"instante": instante, "subsistema": subsistema, **valores, "rampa_mw_h": subtrair(valores["carga_liquida_mwmed"], antes)})
    return resultado
