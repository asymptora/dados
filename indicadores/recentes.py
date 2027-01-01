"""Valores mais recentes: o último valor de cada série e as lacunas dos últimos 30 dias.

Cada série vai até o último dia completo do seu conjunto, como a coleta gravou em
estado/fontes.json. As datas são diferentes, e por isso a página não tem variação nem
comparação. Ela é sempre a de hoje: o dia pedido na montagem não vale aqui.

As lacunas saem de qualidade/AAAA.csv, uma por dia e conjunto, com o que a fonte deixou
de publicar e o que a Asymptora fez. A janela é a dos painéis, de 30 dias.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from indicadores import hidrologia, leitura, pagina

JANELA = 30
#: Desde a 1.1, a hora em que o último arquivo de cada série chegou.
VERSAO = "1.1"
EOLICA, SOLAR = "restricao_coff_eolica_usi", "restricao_coff_fotovoltaica"
DEC = "indicadores-coletivos-de-continuidade-dec-e-fec"
SUBMERCADOS = tuple(pagina.SUBMERCADOS)
SEM_VALOR = "a fonte deixou o valor do dia vazio"
#: Começo do nome do arquivo de DEC e FEC em estado/distribuicao.json.
ARQUIVO_DO_DEC = "indicadores-continuidade-coletivos-20"


# ---------------------------------------------------------------- séries


def media_do_dia(tabela: pd.DataFrame, coluna: str, dia: date, subsistemas: Iterable[str]) -> float | None:
    """Média das 24 horas da soma dos subsistemas. None quando falta uma hora."""
    area = "submercado" if "submercado" in tabela else "subsistema"
    do_dia = tabela[tabela.dia == pd.Timestamp(dia)]
    horas = do_dia.pivot(index="hora", columns=area, values=coluna).reindex(index=leitura.HORAS, columns=list(subsistemas))
    return None if horas.isna().to_numpy().any() else float(horas.sum(axis=1).mean())


def corte_do_dia(cortes: pd.DataFrame, dia: date) -> float | None:
    """Energia não gerada final de eólica e solar, em GWh. Dia sem linha é dia sem corte."""
    valores = cortes.loc[cortes.dia == pd.Timestamp(dia), "energia_nao_gerada_final_mwh"]
    return None if valores.isna().any() else float(valores.sum()) / 1000


def dec_do_brasil(continuidade: pd.DataFrame, ate: str) -> float | None:
    """DEC dos 12 meses até `ate` (AAAA-MM), ponderado pelos consumidores de cada estado."""
    estados = continuidade[continuidade.periodo.str.endswith(f"/{ate}")]
    if estados.empty or (estados.meses != 12).any() or estados.dec_horas.isna().any():
        return None
    return float((estados.dec_horas * estados.consumidores).sum() / estados.consumidores.sum())


def atualizado_em(raiz: Path, fonte: str, conjunto: str) -> str:
    """Quando a coleta recebeu o arquivo da fonte com o último dado do conjunto.

    A hora só muda quando a fonte publica um arquivo diferente: uma verificação sem
    novidade, ou sem resposta, não a altera.
    """
    if fonte == "ONS":
        arquivos = json.loads((raiz / "manifesto" / "ons" / f"{conjunto}.json").read_text(encoding="utf-8"))["arquivos"].values()
        return max(arquivos, key=lambda a: (a.get("cobre_ate") or "", a["coletado_em"]))["coletado_em"]
    if fonte == "CCEE":
        estado = json.loads((raiz / "estado" / "ccee.json").read_text(encoding="utf-8"))
        return estado["arquivos"][f"{conjunto}_{estado['cobre_ate'][:4]}"]["coletado_em"]
    arquivos = json.loads((raiz / "estado" / "distribuicao.json").read_text(encoding="utf-8"))["arquivos"]
    return max(a["coletado_em"] for nome, a in arquivos.items() if nome.startswith(ARQUIVO_DO_DEC))


def _mais_atrasado(situacoes: list[dict]) -> dict:
    """O conjunto que segura um valor feito de vários; no empate, o que não está em dia."""
    return min(situacoes, key=lambda s: (s["ultimo_completo"], s["situacao"] == "em_dia"))


def _series(ctx: pagina.Contexto) -> list[dict]:
    situacao = {c["conjunto"]: c for c in ctx.conjuntos}

    def item(nome: str, rotulo: str, unidade: str, etiqueta: str, conjuntos: tuple[str, ...], conta) -> dict:
        s = _mais_atrasado([situacao[c] for c in conjuntos])
        ate = s["ultimo_completo"]
        valor = pagina.numero(conta(ate))
        bloco = {"id": nome, "rotulo": rotulo, "valor": valor, "unidade": unidade, "etiqueta": etiqueta, "fonte": s["fonte"], "conjunto": s["conjunto"]}
        bloco |= {"dado_ate": ate, "esperado_ate": s["esperado_ate"], "situacao": s["situacao"]}
        bloco["atualizado_em"] = atualizado_em(ctx.raiz, s["fonte"], s["conjunto"])
        return bloco | ({"motivo": SEM_VALOR} if valor is None else {})

    def do_mes(serie: str, dia: str) -> pd.DataFrame:
        ano = int(dia[:4])
        return leitura.ler(serie, desde=ano, ate=ano, raiz=ctx.raiz)

    def preco(serie: str, coluna: str, sub: str):
        return lambda dia: media_do_dia(do_mes(serie, dia), coluna, date.fromisoformat(dia), [sub])

    def armazenada(dia: str) -> float | None:
        percentual, _ = hidrologia.armazenamento(do_mes("ons/ear-diario", dia))
        return hidrologia.valor_no_dia(percentual[hidrologia.SIN], date.fromisoformat(dia))

    def carga(dia: str) -> float | None:
        media = media_do_dia(do_mes("ons/carga-horaria", dia), "carga_mwmed", date.fromisoformat(dia), SUBMERCADOS)
        return None if media is None else media / 1000

    return [
        item("pld_medio_se_co", "PLD médio, SE/CO", "R$/MWh", "calculado", ("pld_horario",), preco("ccee/pld-horario", "pld_rs_mwh", "SE")),
        item("cmo_medio_se_co", "CMO médio, SE/CO", "R$/MWh", "calculado", ("cmo-semi-horario",), preco("ons/cmo-horario", "cmo_rs_mwh", "SE")),
        item("cmo_medio_n", "CMO médio, N", "R$/MWh", "calculado", ("cmo-semi-horario",), preco("ons/cmo-horario", "cmo_rs_mwh", "N")),
        item("energia_armazenada_sin", "Energia armazenada, SIN", "%", "calculado", ("ear-diario-por-subsistema",), armazenada),
        item("corte_eolico_solar", "Corte eólico e solar", "GWh", "preliminar", (EOLICA, SOLAR), lambda dia: corte_do_dia(do_mes("ons/cortes-horario", dia), date.fromisoformat(dia))),
        item("carga_media_sin", "Carga média, SIN", "GW", "calculado", ("curva-carga",), carga),
        item("dec_brasil", "DEC do Brasil, 12 meses", "horas", "calculado", (DEC,), lambda mes: dec_do_brasil(do_mes("aneel/continuidade-uf", mes), mes)),
    ]


# ---------------------------------------------------------------- lacunas

#: Nome para a tela de cada grandeza de qualidade/, com o artigo.
GRANDEZAS = {
    "geracao hidraulica": "a geração hidráulica",
    "geracao termica": "a geração térmica",
    "geracao nuclear": "a geração nuclear",
    "geracao eolica": "a geração eólica",
    "geracao solar": "a geração solar",
    "geracao mmgd": "a MMGD",
    "carga": "a carga",
    "carga e geracao": "a carga e a geração",
    "cmo": "o CMO",
    "pld": "o PLD",
    "ear": "a energia armazenada",
    "ena": "a afluência",
    "ena armazenavel": "a afluência armazenável",
    "intercambio": "o intercâmbio",
    "cortes eolica": "o corte eólico",
    "cortes solar": "o corte solar",
    "cortes finais eolica": "o corte final eólico",
    "cortes finais solar": "o corte final solar",
    "geracao apurada eolica": "a geração das eólicas apuradas",
    "geracao apurada solar": "a geração das solares apuradas",
    "minutos de corte eolica": "os minutos de corte eólico",
    "minutos de corte solar": "os minutos de corte solar",
}
#: Conta da Asymptora, e não algo que a fonte publicou.
DA_ASYMPTORA = "cortes pela regra atual"
SEM_DADOS, SEM_ARQUIVO = "sem dados", "sem o arquivo do mês"
AS_FONTES = {"ONS": "O ONS", "CCEE": "A CCEE", "ANEEL": "A ANEEL"}


def _lista(itens: list[str]) -> str:
    return itens[0] if len(itens) == 1 else f"{', '.join(itens[:-1])} e {itens[-1]}"


def _br(valor: float) -> str:
    casas = 0 if abs(valor) >= 10 or float(valor).is_integer() else 3
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def _dia_mes(dia: str) -> str:
    return f"{dia[8:10]}/{dia[5:7]}"


def _separa(grandeza: str) -> tuple[str, str | None]:
    """("geracao solar NE") vira ("geracao solar", "NE")."""
    nome, _, sub = grandeza.rpartition(" ")
    return (nome, sub) if sub in SUBMERCADOS else (grandeza, None)


def _onde(subs: list[str]) -> str:
    if not subs:
        return ""
    if set(subs) == set(SUBMERCADOS):
        return " nos quatro submercados"
    return " " + _lista([f"no {pagina.SUBMERCADOS[s][0]}" for s in SUBMERCADOS if s in subs])


def _trecho(nome: str, motivo: str, valor: float, referencia: float) -> str:
    """Como cada motivo de qualidade/ aparece na frase."""
    if motivo == SEM_DADOS:
        return f"sem {nome}"
    if motivo == "faltam horas":
        return f"com {nome} em {_br(valor)} das {_br(referencia)} horas"
    if motivo == "valor baixo":
        return f"com {nome} em {_br(valor)} MWmed, contra mediana de {_br(referencia)} nos dias vizinhos"
    if motivo == "não fecham":
        return f"com diferença de até {_br(valor)} MWmed numa hora entre {nome}"
    if motivo == "a fonte deixou o valor vazio":
        return f"com {nome} vazio em {_br(valor)} de {_br(referencia)} linhas"
    if motivo == "fora do nível dos dias vizinhos":
        return f"com {nome} em {_br(valor)}, contra mediana de {_br(referencia)} nos dias vizinhos"
    if motivo == "acima do pico dos dias vizinhos":
        return f"com {nome} em {_br(valor)} MWmed numa hora, contra pico de {_br(referencia)} nos dias vizinhos"
    if motivo == "energia e percentual não conferem":
        return f"com {nome} em MWmed e em % da MLT que não conferem"
    if motivo in ("valor negativo", "abaixo do mínimo", "acima do máximo"):
        lado = "acima" if motivo == "acima do máximo" else "abaixo"
        return f"com {nome} em {_br(valor)}, {lado} do limite de {_br(referencia)} da nossa conferência"
    return f"com {nome}: {motivo}"


def aconteceu(fonte: str, marcas: pd.DataFrame) -> str:
    """Uma frase com tudo o que faltou num conjunto, num dia."""
    # Submercados com o mesmo problema viram um trecho só.
    trechos: dict[tuple, list[str]] = {}
    for m in marcas.itertuples():
        nome, sub = _separa(m.grandeza)
        # A referência de "sem dados" é a mediana de cada submercado: não separa.
        chave = (nome, m.motivo) + ((None, None) if m.motivo == SEM_DADOS else (m.valor, m.referencia))
        trechos.setdefault(chave, []).extend([sub] if sub else [])
    # Primeiro o que não veio, depois o que veio com problema.
    frases = sorted(((GRANDEZAS.get(nome, nome) + _onde(subs), *resto) for (nome, *resto), subs in trechos.items()), key=lambda f: f[1] != SEM_DADOS)
    nome, motivo, *_ = frases[0]
    if len(frases) == 1 and motivo == SEM_DADOS:
        return f"{AS_FONTES[fonte]} não publicou {nome}."
    if len(frases) == 1 and motivo == SEM_ARQUIVO:
        return f"{AS_FONTES[fonte]} não publicou o arquivo do mês com {nome}."
    return f"{AS_FONTES[fonte]} publicou o dia {_lista([_trecho(*f) for f in frases])}."


def _situacao(marcas: pd.DataFrame) -> str:
    """A situação do dia: a das marcas, se for uma só; senão, parcial."""
    unicas = set(marcas.situacao)
    return unicas.pop() if len(unicas) == 1 else "parcial"


#: Grandezas em que as médias e as faixas trocam o valor suspeito (suspeitos.py). A geração fica fora: só a captura a troca.
TROCADAS = ("cmo", "ear", "ena")


def fizemos(dia: str, situacao: str, resolvido_em: str | None, ultimo_completo: str | None, grandezas: Iterable[str] = ()) -> str:
    if resolvido_em:
        return f"Usamos o dado corrigido pela fonte, desde {_dia_mes(resolvido_em)}."
    if situacao == "suspeito":
        trocadas = {_separa(g)[0] in TROCADAS for g in grandezas}
        nas_contas = " Nas médias e nas faixas, usamos os valores vizinhos." if trocadas == {True} else ""
        return f"Mantivemos o valor da fonte, com a marca de suspeito.{nas_contas}"
    if ultimo_completo and dia > ultimo_completo:
        return f"Mantivemos {_dia_mes(ultimo_completo)} como último dia completo."
    if situacao == "ausente":
        return "Lacuna nos gráficos, sem estimativa."
    return "Mantivemos o valor da fonte, com a marca de parcial, sem estimativa."


def lacunas(qualidade: pd.DataFrame, conjuntos: Iterable[dict], dia: date, dias: int = JANELA) -> list[dict]:
    """Uma linha por dia e conjunto nos `dias` até `dia`, da mais nova para a mais antiga."""
    por_nome = {c["conjunto"]: c for c in conjuntos}
    inicio = str(dia - timedelta(days=dias - 1))
    q = qualidade.assign(data=qualidade.data.dt.strftime("%Y-%m-%d"))
    q = q[(q.data >= inicio) & (q.data <= str(dia)) & ~q.grandeza.str.startswith(DA_ASYMPTORA)]
    linhas = []
    for (data, conjunto), marcas in q.groupby(["data", "conjunto"]):
        c = por_nome[conjunto]
        situacao = _situacao(marcas)
        # Só está resolvido quando a fonte corrigiu tudo.
        resolvido = None if marcas.resolvido_em.isna().any() else marcas.resolvido_em.max()
        linhas.append(
            {
                "data": data,
                "fonte": c["fonte"],
                "conjunto": conjunto,
                "situacao": situacao,
                "aconteceu": aconteceu(c["fonte"], marcas),
                "fizemos": fizemos(data, situacao, resolvido, c["ultimo_completo"], marcas.grandeza),
                "detectado_em": marcas.detectado_em.min(),
                "resolvido_em": resolvido,
            }
        )
    return sorted(linhas, key=lambda l: l["data"], reverse=True)


# ---------------------------------------------------------------- arquivo


def montar(ctx: pagina.Contexto) -> dict:
    """O arquivo da página Valores mais recentes."""
    series = _series(ctx)
    dia = max(date.fromisoformat(s["dado_ate"]) for s in series if len(s["dado_ate"]) == 10)
    # A tabela inteira: um ano sem nenhuma falha não tem arquivo, e lacunas() já corta pela data.
    marcas = leitura.qualidade(ctx.raiz)
    # A situação traz todos os conjuntos que a coleta acompanha, e não só os da tabela.
    todos = [c["conjunto"] for c in ctx.conjuntos]
    return pagina.arquivo("recentes", ctx, dia, todos, {}, {}) | {"versao_do_esquema": VERSAO, "series": series, "lacunas": lacunas(marcas, ctx.conjuntos, dia)}
