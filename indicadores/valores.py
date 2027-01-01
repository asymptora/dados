"""As conferências de valor: o que não pode sair em página nenhuma.

Três regras, todas de impossibilidade, e não de valor estranho: carga líquida negativa,
parcela fora de 0 a 100% e PLD fora do piso e do teto do ano. Quem foge delas fica de
fora, com a regra e o valor escritos. A página continua com o último arquivo bom, e as
outras saem. O valor da fonte não é mudado.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import NamedTuple

import pandas as pd

#: Unidades que são parte de um todo. Ficam de fora as que passam de 100 de verdade: a
#: energia armazenada (112,5% no Norte, em 2011), a afluência em % da MLT e o DEC em % do limite.
PARCELAS = ("% das horas", "% da geração possível", "% do corte", "% dos consumidores")
CARGA_LIQUIDA = "carga líquida negativa"
PARCELA = "parcela fora de 0 a 100%"
PLD = "PLD fora do piso e do teto"
#: Folga de arredondamento, em R$/MWh: o PLD e os limites saem com duas casas.
FOLGA = 0.005


class Achado(NamedTuple):
    item: str
    regra: str
    valor: str


class ForaDaRegra(ValueError):
    """Uma página com valor impossível."""

    def __init__(self, achados: list[Achado]) -> None:
        self.achados = achados
        super().__init__("; ".join(f"{a.regra}, {a.item}: {a.valor}" for a in achados))


def br(valor: float, casas: int = 2) -> str:
    """O número como nas páginas, sem zero à direita."""
    inteiro, _, resto = f"{valor:,.{casas}f}".partition(".")
    resto = resto.rstrip("0")
    return inteiro.replace(",", ".") + (f",{resto}" if resto else "")


def _valores(a: dict) -> Iterator[tuple[str, str, str, float, dict]]:
    """Cada valor do arquivo: onde está, o nome da grandeza, a unidade, o valor e o período."""
    for nome, i in a["indicadores"].items():
        yield nome, nome, i["unidade"], i["valor"], i["periodo"]
    for nome, g in a["graficos"].items():
        for s in g["series"]:
            for eixo, v in zip(g["eixo"], s["valores"]):
                yield f"{nome}, {s['id']}, {eixo}", s["id"], g["unidade"], v, g["periodo"]
    for nome, t in a["tabelas"].items():
        for posicao, coluna in enumerate(t["colunas"]):
            if unidade := coluna.get("unidade"):
                for linha in t["linhas"]:
                    yield f"{nome}, {coluna['id']}, {linha[0]}", coluna["id"], unidade, linha[posicao], t["periodo"]


def _limites(limites: pd.DataFrame, inicio: int, fim: int) -> tuple[float, float] | None:
    """O menor piso e o maior teto dos anos do período; sem um deles, não há o que conferir."""
    anos = range(inicio, fim + 1)
    if not all(a in limites.index for a in anos):
        return None
    return float(limites["piso"].loc[list(anos)].min()), float(limites["teto_horario"].loc[list(anos)].max())


def _do_pld(item: str, valor: float, limite: tuple[float, float] | None) -> Achado | None:
    if limite is None or limite[0] - FOLGA <= valor <= limite[1] + FOLGA:
        return None
    return Achado(item, PLD, f"{br(valor)} R$/MWh, com limites de {br(limite[0])} a {br(limite[1])}")


def conferir(a: dict, limites: pd.DataFrame) -> list[Achado]:
    """O que foge das regras no arquivo de uma página. Valor que falta não é erro."""
    achados = []
    for item, grandeza, unidade, v, periodo in _valores(a):
        if v is None or isinstance(v, str):
            continue
        if unidade in PARCELAS and not 0 <= v <= 100:
            achados.append(Achado(item, PARCELA, f"{br(v)} {unidade}"))
        elif grandeza.endswith("carga_liquida") and v < 0:
            achados.append(Achado(item, CARGA_LIQUIDA, f"{br(v)} {unidade}"))
        elif grandeza.split("_")[0] == "pld" and unidade == "R$/MWh":
            if achado := _do_pld(item, v, _limites(limites, int(periodo["inicio"][:4]), int(periodo["fim"][:4]))):
                achados.append(achado)
    return achados


def pld_por_hora(pld: dict[str, pd.DataFrame], limites: pd.DataFrame) -> list[Achado]:
    """O PLD publicado, hora a hora: a média e a mediana da página escondem uma hora errada."""
    achados = []
    for submercado, grade in pld.items():
        ano = pd.Series(grade.index.year, index=grade.index)
        piso, teto = ano.map(limites["piso"]), ano.map(limites["teto_horario"])
        fora = grade.lt(piso - FOLGA, axis=0) | grade.gt(teto + FOLGA, axis=0)
        for dia in grade.index[fora.any(axis=1)]:
            for hora in grade.columns[fora.loc[dia]]:
                achados.append(_do_pld(f"PLD do {submercado}, {dia:%d/%m/%Y}, {hora}h", float(grade.loc[dia, hora]), _limites(limites, dia.year, dia.year)))
    return [a for a in achados if a]


def exigir(achados: list[Achado]) -> None:
    if achados:
        raise ForaDaRegra(achados)
