"""Os blocos do arquivo que cada página do site lê, no formato de esquemas/.

Cada módulo de painel tem uma função `montar(contexto)`, que devolve o arquivo
inteiro. Aqui fica o que é igual em todos: arredondamento, motivo do que falta,
licença, situação das fontes e dia da página.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from indicadores import estatistica

VERSAO_DO_ESQUEMA = "1.0"
CASAS = 6
SEM_DADO = "a fonte não tem dado suficiente no período"
#: Nome para a tela e final do nome do gráfico de cada submercado, na ordem das páginas.
SUBMERCADOS = {"SE": ("SE/CO", "se-co"), "S": ("S", "s"), "NE": ("NE", "ne"), "N": ("N", "n")}

_CC_BY = "https://creativecommons.org/licenses/by/4.0/"
LICENCAS = {
    "ONS": {
        "fonte": "ONS",
        "licenca": "Creative Commons Atribuição (CC BY), conforme os termos do portal de dados abertos do ONS; cálculos da Asymptora em CC BY 4.0",
        "endereco": _CC_BY,
        "atribuicao": "Asymptora, a partir de dados do ONS. Fonte: ONS, Dados Abertos (dados.ons.org.br)",
    },
    "CCEE": {
        "fonte": "CCEE",
        "licenca": "Creative Commons Atribuição 4.0 Internacional (CC BY 4.0); cálculos da Asymptora na mesma licença",
        "endereco": _CC_BY,
        "atribuicao": "Asymptora, a partir de dados da CCEE. Fonte: CCEE, Dados Abertos (dadosabertos.ccee.org.br)",
    },
    "ANEEL": {
        "fonte": "ANEEL",
        "licenca": "Open Database License (ODbL) 1.0; esta base derivada sai na mesma licença",
        "endereco": "https://opendatacommons.org/licenses/odbl/1-0/",
        "atribuicao": "Fonte: ANEEL, Dados Abertos (dadosabertos.aneel.gov.br); agregação: Asymptora, asymptora/dados",
    },
}
_SITUACAO = ("fonte", "conjunto", "situacao", "motivo", "esperado_ate", "cobre_ate", "ultimo_completo")


@dataclass(frozen=True)
class Contexto:
    raiz: Path
    #: Commit do asymptora/dados de que saem os valores.
    commit: str
    #: Instante da montagem, em Brasília.
    gerado_em: str
    #: `conjuntos` de estado/fontes.json.
    conjuntos: tuple[dict, ...]
    #: `ultima` e `proxima` verificação.
    verificacao: dict
    #: Para refazer uma página antiga. Sem ele, vale o último dia completo.
    dia: date | None = None

    def situacao(self, conjuntos: Sequence[str]) -> list[dict]:
        """A situação de cada conjunto da página, na ordem pedida."""
        por_nome = {c["conjunto"]: c for c in self.conjuntos}
        if faltam := [c for c in conjuntos if c not in por_nome]:
            raise ValueError(f"estado/fontes.json sem {', '.join(faltam)}")
        return [
            {k: por_nome[c][k] for k in _SITUACAO} | ({"tentativas_em": t} if (t := por_nome[c].get("tentativas_em")) else {})
            for c in conjuntos
        ]

    def dia_da_pagina(self, conjuntos: Sequence[str]) -> date:
        """O último dia em que todos os conjuntos da página estão completos."""
        if self.dia:
            return self.dia
        completos = {s["conjunto"]: s["ultimo_completo"] for s in self.situacao(conjuntos)}
        if vazios := [c for c, d in completos.items() if d is None]:
            raise ValueError(f"sem dia completo: {', '.join(vazios)}")
        return date.fromisoformat(min(completos.values()))


def contexto(raiz: Path, commit: str, gerado_em: str, dia: date | None = None) -> Contexto:
    def ler(nome: str) -> dict:
        return json.loads((raiz / "estado" / nome).read_text(encoding="utf-8"))

    verificacao = ler("verificacao.json")
    return Contexto(
        raiz=raiz,
        commit=commit,
        gerado_em=gerado_em,
        conjuntos=tuple(ler("fontes.json")["conjuntos"]),
        verificacao={"ultima": verificacao["verificada_em"], "proxima": verificacao["proxima_tentativa_em"]},
        dia=dia,
    )


# ---------------------------------------------------------------- blocos


def numero(v) -> float | int | None:
    """O valor com até seis casas. NaN e None viram nulo; contagem inteira continua inteira."""
    if v is None:
        return None
    if isinstance(v, int):
        return v
    v = float(v)
    if math.isnan(v):
        return None
    if math.isinf(v):
        raise ValueError("valor infinito")
    return round(v, CASAS) + 0.0


def periodo(fim: date, dias: int = 1) -> dict:
    return {"inicio": str(fim - timedelta(days=dias - 1)), "fim": str(fim)}


def referencia(descricao: str, valor: float | None, amostra: Iterable, aviso: str | None = None) -> dict:
    """A faixa de uma amostra e a posição do valor nela."""
    valores = list(amostra)
    f = estatistica.faixa(valores)
    if f is None:
        bloco = {"descricao": descricao, "minimo": None, "mediana": None, "maximo": None, "amostra": None, "motivo": SEM_DADO}
    else:
        bloco = {"descricao": descricao, "minimo": numero(f.minimo), "mediana": numero(f.mediana), "maximo": numero(f.maximo), "amostra": f.amostra}
        if p := estatistica.posicao(valor, valores):
            bloco["posicao"] = {"situacao": p["situacao"], "percentil": numero(p["percentil"])}
    return bloco | ({"aviso": aviso} if aviso else {})


def indicador(valor, unidade: str, periodo: dict, etiqueta: str, fonte: str, metodo: str | None, *, recorte: str | None = None, referencia: dict | None = None, motivo: str = SEM_DADO) -> dict:
    bloco = {"valor": numero(valor), "unidade": unidade, "periodo": periodo, "etiqueta": etiqueta, "fonte": fonte, "metodo": metodo}
    if recorte:
        bloco["recorte"] = recorte
    if referencia:
        bloco["referencia"] = referencia
    if bloco["valor"] is None:
        bloco["motivo"] = motivo
    return bloco


def serie(nome: str, rotulo: str, valores: Iterable, motivo: str = SEM_DADO) -> dict:
    bloco = {"id": nome, "rotulo": rotulo, "valores": [numero(v) for v in valores]}
    if all(v is None for v in bloco["valores"]):
        bloco["motivo"] = motivo
    return bloco


def linha(nome: str, rotulo: str, valor: float) -> dict:
    return {"id": nome, "rotulo": rotulo, "valor": numero(valor)}


def grafico(unidade: str, periodo: dict, etiqueta: str, fonte: str, metodo: str | None, eixo: Iterable[str], series: list[dict], *, recorte: str | None = None, linhas: list[dict] | None = None) -> dict:
    bloco = {"unidade": unidade} | ({"recorte": recorte} if recorte else {})
    bloco |= {"periodo": periodo, "etiqueta": etiqueta, "fonte": fonte, "metodo": metodo, "eixo": list(eixo), "series": series}
    for s in series:
        if len(s["valores"]) != len(bloco["eixo"]):
            raise ValueError(f"a série {s['id']} tem {len(s['valores'])} valores num eixo de {len(bloco['eixo'])}")
    return bloco | ({"linhas": linhas} if linhas else {})


def arquivo(nome: str, ctx: Contexto, dia: date, conjuntos: Sequence[str], indicadores: dict, graficos: dict, tabelas: dict | None = None) -> dict:
    situacao = ctx.situacao(conjuntos)
    fontes = {s["fonte"] for s in situacao}
    return {
        "versao_do_esquema": VERSAO_DO_ESQUEMA,
        "pagina": nome,
        "commit_dos_dados": ctx.commit,
        "gerado_em": ctx.gerado_em,
        "licencas": [v for f, v in LICENCAS.items() if f in fontes],
        "dia": str(dia),
        "verificacao": ctx.verificacao,
        "situacao": situacao,
        "indicadores": indicadores,
        "graficos": graficos,
        "tabelas": tabelas or {},
    }


def texto(pagina: dict) -> str:
    """O JSON do arquivo, com cada lista de números em uma linha só."""
    bruto = json.dumps(pagina, ensure_ascii=False, indent=2, allow_nan=False)
    return re.sub(r"\[\s+([^\[\]{}]*?)\s+\]", lambda m: "[" + re.sub(r"\s*\n\s*", " ", m.group(1)) + "]", bruto) + "\n"
