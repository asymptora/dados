"""SIN no dia: um arquivo por dia fechado, em dias/AAAA-MM-DD.json, com versões.

Um dia fecha quando carga, geração, cortes, CMO, PLD, reservatório e intercâmbio dele
estão publicados e completos. Se a fonte não corrige uma falta em sete dias, contados
do próprio dia, ele fecha com a lacuna escrita.

- Versão 1: no fechamento. Versão 2: em até sete dias. Versão 3: 30 dias depois.
- Depois da terceira: só quando a fonte faz uma revisão relevante (revisoes/AAAA.csv) que
  muda a página.
- A qualquer momento: quando a fonte corrige a carga média do dia em mais de 2%. Essa
  versão não conta no calendário: as de sete e de 30 dias saem do mesmo jeito, com o
  número seguinte.
- Um dia com valor impossível (valores.py) não fecha nem ganha versão, mesmo com o prazo
  vencido: fica como está até a fonte corrigir.
- Um dia errado é reaberto à mão, com --reabrir, sem esperar a data da versão seguinte.

Cada versão guarda tudo o que a página mostra, inclusive as faixas históricas. A página
de um dia não lê nenhuma série, e só muda com uma versão nova, que diz o que mudou.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from indicadores import hidrologia, leitura, operacao, pagina, preco, recentes, valores
from indicadores.pagina import grafico, indicador, referencia, serie

#: 1.1: `fechamento` pode trazer `correcao`.
VERSAO = "1.1"
#: O primeiro dia com página própria.
INICIO = date(2026, 12, 19)
#: Dias, contados do próprio dia, até ele fechar com a lacuna escrita.
PRAZO = 7
#: Dias depois do fechamento em que sai cada versão.
VERSOES = {2: 7, 3: 30}
#: Parte da carga média do dia que, mudada pela fonte, abre versão sem esperar o calendário.
#: Medido nos dias de 19 a 29/12/2026, do fechamento até 31/12: 25/12 mudou 31,9%; os outros
#: dez, 0,6% ou menos. O corte não serve de gatilho: de 24 a 28/12, mudou de 16% a 35% só por
#: consolidação da fonte.
MUDANCA_DA_CARGA = 0.02
#: Os dias iguais da semana com que a carga é comparada, os mesmos de Operação e rede.
DIAS_IGUAIS = operacao.DIAS_IGUAIS
JANELA = 30
#: Dias do quadro de revisões: enquanto o ONS ainda consolida os cortes (coletor/revisoes.py).
DIAS_DE_REVISAO = 7
FINAL = "energia_nao_gerada_final_mwh"
EOLICA, SOLAR = "restricao_coff_eolica_usi", "restricao_coff_fotovoltaica"
CONJUNTOS = ("cmo-semi-horario", "curva-carga", "geracao-usina-2", EOLICA, SOLAR, "ear-diario-por-subsistema", "intercambio-nacional", "pld_horario")
#: O que cada conjunto traz, para dizer que ele não veio.
NOMES = {
    "cmo-semi-horario": "o CMO",
    "curva-carga": "a carga",
    "geracao-usina-2": "a geração",
    EOLICA: "o corte eólico",
    SOLAR: "o corte solar",
    "ear-diario-por-subsistema": "a energia armazenada",
    "intercambio-nacional": "o intercâmbio",
    "pld_horario": "o PLD",
}
#: Situações em que não se sabe se a fonte publicou: o dia espera.
SEM_RESPOSTA = ("fora_do_ar", "falha_nossa")
#: Séries de revisoes/ que entram na página.
SERIES_DA_PAGINA = ("cmo-horario", "carga-horaria", "geracao-horaria", "cortes-horario", "ear-diario")
SEMANA = ("segundas-feiras", "terças-feiras", "quartas-feiras", "quintas-feiras", "sextas-feiras", "sábados", "domingos")
HORAS = [f"{h}h" for h in leitura.HORAS]
AVISO_DO_CORTE = "os dias da faixa estão em estágios diferentes de revisão pela fonte"
NOMES_NA_TELA = {
    "pld_medio": "PLD médio",
    "horas_no_piso": "Horas no piso",
    "carga_media": "Carga média",
    "corte_eolico_solar": "Corte eólico e solar",
    "energia_armazenada": "Energia armazenada",
    "carga-e-carga-liquida": "Carga e carga líquida",
    "corte-por-fonte": "Corte por fonte",
    "cmo-e-pld": "CMO e PLD",
}


@dataclass(frozen=True)
class Series:
    operacao: operacao.Series
    hidrologia: hidrologia.Series
    pld: pd.DataFrame
    limites: pd.DataFrame
    qualidade: pd.DataFrame
    #: Cada valor que o corte de um dia já teve: data, fonte, coletado_em, valor_final_mwh.
    historico: pd.DataFrame


def carregar(raiz: Path = leitura.RAIZ, desde: date = INICIO) -> Series:
    """As séries para montar os dias a partir de `desde`, com os 91 dias de comparação antes dele."""
    ano = (desde - timedelta(days=7 * DIAS_IGUAIS)).year
    pld = leitura.ler("ccee/pld-horario", desde=ano, raiz=raiz)
    return Series(
        operacao=operacao.carregar(raiz, desde=ano),
        hidrologia=hidrologia.carregar(raiz, desde=desde.year - hidrologia.estatistica.ANOS_DA_FAIXA),
        pld=leitura.grade(pld[pld.submercado == "SE"], "pld_rs_mwh"),
        limites=preco.limites_do_pld(raiz),
        qualidade=leitura.qualidade(raiz, desde=ano),
        historico=pd.read_csv(raiz / "revisoes" / "cortes-por-dia.csv", comment="#", dtype={"data": str, "coletado_em": str}),
    )


# ---------------------------------------------------------------- o que falta no dia


def lacunas(s: Series, conjuntos: dict[str, dict], dia: date) -> list[str]:
    """Uma frase por conjunto que não veio ou veio incompleto no dia. Vazia: o dia está completo."""
    q = s.qualidade
    abertas = q[(q.data == pd.Timestamp(dia)) & q.situacao.isin(["ausente", "parcial"]) & q.resolvido_em.isna()]
    frases = []
    for nome in CONJUNTOS:
        c = conjuntos[nome]
        if c["cobre_ate"] is None or str(dia) > c["cobre_ate"]:
            frases.append(f"{recentes.AS_FONTES[c['fonte']]} não publicou {NOMES[nome]}.")
        elif not (marcas := abertas[abertas.conjunto == nome]).empty:
            frases.append(recentes.aconteceu(c["fonte"], marcas))
    return frases


# ---------------------------------------------------------------- blocos da página


def cortes_por_dia(s: Series, dia: date, dias: int = JANELA) -> pd.DataFrame:
    """MWh finais por dia e fonte: zero no dia sem corte, vazio no não apurado ou sem o valor final."""
    d = operacao.janela(dia, dias)
    c = s.operacao.cortes[s.operacao.cortes.dia.isin(d)]
    soma = c.groupby(["dia", "fonte"])[FINAL].agg(lambda v: v.sum(skipna=False)).unstack("fonte")
    presente = c.groupby(["dia", "fonte"]).size().unstack("fonte").reindex(index=d, columns=operacao.FONTES_CORTADAS)
    soma = soma.reindex(index=d, columns=operacao.FONTES_CORTADAS).astype(float).where(presente.notna(), 0.0)
    return soma.where(pd.DataFrame({f: d.isin(s.operacao.apurados[f]) for f in operacao.FONTES_CORTADAS}, index=d))


def _na_hora(grade: pd.DataFrame, dia: date) -> pd.Series:
    d = pd.Timestamp(dia)
    return grade.loc[d] if d in grade.index else pd.Series(float("nan"), index=leitura.HORAS)


def _media(horas: pd.Series) -> float | None:
    return None if horas.isna().any() else float(horas.mean())


def _indicadores(s: Series, dia: date) -> dict:
    d = pagina.periodo(dia)
    pld, piso = _na_hora(s.pld, dia), s.limites["piso"].get(dia.year)
    no_piso = None if pld.isna().any() or piso is None else int((pld == piso).sum())
    o = s.operacao
    carga = _media(_na_hora(o.carga, dia))
    iguais = operacao.so_completos(o, o.carga, operacao.dias_iguais(dia))
    amostra = [None if v is None else v / 1000 for v in (_media(iguais.loc[i]) for i in iguais.index)]
    completos = sum(v is not None for v in amostra)
    # O dia e os 30 anteriores. Com ele na faixa, um recorde seria o próprio máximo, e nunca apareceria acima.
    cortes = cortes_por_dia(s, dia, JANELA + 1).sum(axis=1, skipna=False) / 1000
    corte, anteriores = cortes.iloc[-1], cortes.iloc[:-1]
    return {
        "pld_medio": indicador(_media(pld), "R$/MWh", d, "calculado", "CCEE", "cmo-e-pld", recorte="SE/CO"),
        "horas_no_piso": indicador(no_piso, "horas", d, "calculado", "CCEE", "cmo-e-pld", recorte="SE/CO"),
        "carga_media": indicador(
            None if carga is None else carga / 1000, "GW", d, "calculado", "ONS", "carga-liquida", recorte="SIN",
            referencia=referencia(f"{completos or DIAS_IGUAIS} {SEMANA[dia.weekday()]} anteriores", None if carga is None else carga / 1000, amostra),
        ),
        "corte_eolico_solar": indicador(corte, "GWh", d, "preliminar", "ONS", "cortes-de-geracao", recorte="SIN", referencia=referencia(f"{JANELA} dias anteriores", corte, anteriores, AVISO_DO_CORTE)),
        "energia_armazenada": hidrologia._indicadores(s.hidrologia, dia)["armazenamento_sin"],
    }


def _graficos(s: Series, dia: date) -> dict:
    d, o = pagina.periodo(dia), s.operacao
    do_dia = o.cortes[o.cortes.dia == pd.Timestamp(dia)]
    por_hora = {}
    for fonte in operacao.FONTES_CORTADAS:
        if pd.Timestamp(dia) not in o.apurados[fonte]:
            por_hora[fonte] = pd.Series(float("nan"), index=leitura.HORAS)
            continue
        horas = do_dia[do_dia.fonte == fonte].groupby("hora")[FINAL].agg(lambda v: v.sum(skipna=False))
        # A hora sem linha não teve corte; a hora com valor vazio não se sabe.
        por_hora[fonte] = pd.Series({h: horas[h] if h in horas.index else 0.0 for h in leitura.HORAS}) / 1000
    return {
        "carga-e-carga-liquida": grafico("GW", d, "calculado", "ONS", "carga-liquida", HORAS, [
            serie("carga", "carga", _na_hora(o.carga, dia) / 1000),
            serie("carga_liquida", "carga líquida", _na_hora(o.liquida, dia) / 1000),
        ]),
        "corte-por-fonte": grafico("GWh por hora", d, "preliminar", "ONS", "cortes-de-geracao", HORAS, [
            serie("eolica", "eólica", por_hora["eolica"]),
            serie("solar", "solar", por_hora["solar"]),
        ]),
        "cmo-e-pld": grafico("R$/MWh", d, "calculado", "CCEE e ONS", "cmo-e-pld", HORAS, [
            serie("cmo_se_co", "CMO SE/CO", _na_hora(o.cmo["SE"], dia)),
            serie("cmo_n", "CMO N", _na_hora(o.cmo["N"], dia)),
            serie("pld_se_co", "PLD SE/CO", _na_hora(s.pld, dia)),
        ], linhas=preco.linhas_do_piso(s.limites, dia, 1)),
    }


def _revisao(s: Series, dia: date) -> dict:
    """A primeira publicação do corte de cada dia contra o valor atual, nos últimos dias até este.

    Só entra o dia em que a primeira publicação foi vista com o valor final. O ONS
    publica esse campo desde 23/12/2026: antes, não se sabe qual foi o primeiro valor.
    """
    h = s.historico.assign(valor=s.historico.valor_final_mwh).sort_values("coletado_em", kind="stable")
    dias = []
    for d in pd.date_range(end=pd.Timestamp(dia), periods=DIAS_DE_REVISAO, freq="D").strftime("%Y-%m-%d"):
        fontes = [h[(h["data"] == d) & (h.fonte == f)] for f in operacao.FONTES_CORTADAS]
        if any(f.empty or pd.isna(f.valor.iloc[0]) or pd.isna(f.valor.iloc[-1]) for f in fontes):
            continue
        primeira, atual = (sum(f.valor.iloc[i] for f in fontes) / 1000 for i in (0, -1))
        bloco = {"data": d, "primeira_coleta": pagina.numero(primeira), "valor_atual": pagina.numero(atual)}
        if primeira:
            bloco["variacao"] = pagina.numero(100 * (atual / primeira - 1))
        dias.append(bloco | {"coletado_em": max(f.coletado_em.iloc[-1] for f in fontes)})
    return {"unidade": "GWh", "fonte": "ONS", "metodo": "cortes-de-geracao", "dias": dias}


def montar(ctx: pagina.Contexto, s: Series, dia: date) -> dict:
    """O arquivo do dia, sem o bloco de fechamento."""
    return pagina.arquivo("dia", ctx, dia, CONJUNTOS, _indicadores(s, dia), _graficos(s, dia)) | {"versao_do_esquema": VERSAO, "revisao": _revisao(s, dia)}


# ---------------------------------------------------------------- versões


def _de_para(antes: float | None, depois: float | None, unidade: str) -> str:
    def br(valor: float | None) -> str:
        return "sem valor" if valor is None else f"{valor:,.{0 if isinstance(valor, int) else 2}f}".translate(str.maketrans(",.", ".,"))

    medida = "" if depois is None else "%" if unidade == "%" else f" {unidade}"
    return f"de {br(antes)} para {br(depois)}{medida}."


def _igual(a: float | None, b: float | None) -> bool:
    """Iguais nas duas casas em que a mudança é escrita."""
    return a is b if None in (a, b) else round(a, 2) == round(b, 2)


def mudou(antes: dict, depois: dict) -> list[str]:
    """O que o leitor vê de diferente entre duas versões, uma frase por item."""
    frases = [f"Faltava, e foi corrigido: {l}" for l in antes["fechamento"]["lacunas"] if l not in depois["fechamento"]["lacunas"]]
    frases += [f"Passou a faltar: {l}" for l in depois["fechamento"]["lacunas"] if l not in antes["fechamento"]["lacunas"]]
    for nome, a in antes["indicadores"].items():
        b, rotulo = depois["indicadores"][nome], NOMES_NA_TELA[nome]
        if not _igual(a["valor"], b["valor"]):
            frases.append(f"{rotulo}: {_de_para(a['valor'], b['valor'], b['unidade'])}")
        for ponto, artigo in (("minimo", "o mínimo"), ("mediana", "a mediana"), ("maximo", "o máximo")):
            x, y = (i.get("referencia", {}).get(ponto) for i in (a, b))
            if not _igual(x, y):
                frases.append(f"{rotulo}, {artigo} da faixa: {_de_para(x, y, b['unidade'])}")
    for nome, a in antes["graficos"].items():
        pares = zip(a["series"], depois["graficos"][nome]["series"])
        horas = {h for x, y in pares for h, v, w in zip(a["eixo"], x["valores"], y["valores"]) if not _igual(v, w)}
        if horas:
            frases.append(f"{NOMES_NA_TELA[nome]}, hora a hora: {len(horas)} {'hora mudou' if len(horas) == 1 else 'horas mudaram'}.")
    return frases


def revisao_relevante(revisoes: pd.DataFrame, dia: date, desde: str) -> bool:
    """Se a fonte fez, depois de `desde`, uma revisão relevante de um período que a página usa."""
    r = revisoes[(revisoes.relevante == "sim") & (revisoes.detectada_em > desde) & revisoes.serie.isin(SERIES_DA_PAGINA)]
    # A carga, o corte e o preço de até 91 dias antes; o reservatório da mesma data em dez anos.
    inicio = str(dia - timedelta(days=7 * DIAS_IGUAIS))
    perto = (r.primeiro_dia <= str(dia)) & (r.ultimo_dia >= inicio)
    datas = [str(hidrologia.estatistica.mesma_data(dia, dia.year - a)) for a in range(hidrologia.estatistica.ANOS_DA_FAIXA + 1)]
    na_data = (r.serie == "ear-diario") & pd.Series([any(p <= d <= u for d in datas) for p, u in zip(r.primeiro_dia, r.ultimo_dia)], index=r.index, dtype=bool)
    return bool((perto & (r.serie != "ear-diario") | na_data).any())


def _ler_revisoes(raiz: Path) -> pd.DataFrame:
    colunas = ["detectada_em", "serie", "primeiro_dia", "ultimo_dia", "relevante"]
    partes = [pd.read_csv(p, comment="#", dtype=str).reindex(columns=colunas) for p in sorted((raiz / "revisoes").glob("[0-9]*.csv"))]
    return pd.concat([pd.DataFrame(columns=colunas, dtype=str), *partes], ignore_index=True)


def _do_calendario(fechamento: dict) -> list[date]:
    """As datas do fechamento e das versões seguintes, sem as que só trouxeram uma correção da carga."""
    return [datetime.fromisoformat(v["fechado_em"]).date() for v in (*fechamento["anteriores"], fechamento) if not v.get("correcao")]


def conferido_aos_30(fechamento: dict) -> bool:
    primeira, *outras = _do_calendario(fechamento)
    return any(d >= primeira + timedelta(days=VERSOES[3]) for d in outras)


def proxima_versao(fechamento: dict, agora: datetime) -> int | None:
    """A versão que já deveria ter saído pelo calendário, ou None. Conta dias, e não horas.

    O número é o do calendário ou, se uma correção já o usou, o seguinte ao da última.
    """
    primeira, *outras = _do_calendario(fechamento)
    if conferido_aos_30(fechamento):
        return None
    devidas = [v for v, dias in VERSOES.items() if agora.date() >= primeira + timedelta(days=dias) and (v == 3 or not outras)]
    return max(max(devidas), fechamento["versao"] + 1) if devidas else None


def carga_por_dia(raiz: Path) -> dict[str, float]:
    """A carga média do SIN em GW, a mesma da página, nos dias com as 24 horas."""
    c = leitura.ler("ons/carga-liquida-horaria", desde=INICIO.year, raiz=raiz)
    media = leitura.dias_completos(leitura.grade(c[c.subsistema == "SIN"], "carga_mwmed")).mean(axis=1).dropna() / 1000
    return dict(zip(media.index.strftime("%Y-%m-%d"), media))


def carga_corrigida(arquivo: dict, carga: float | None) -> bool:
    """Se a carga média de hoje difere da que está na página do dia em mais de MUDANCA_DA_CARGA."""
    na_pagina = arquivo["indicadores"]["carga_media"]["valor"]
    return None not in (na_pagina, carga) and abs(carga - na_pagina) > MUDANCA_DA_CARGA * na_pagina


class PedidoInvalido(ValueError):
    """O dia pedido não pode ser reaberto."""


def _conferir_pedidos(raiz: Path, s: Series, conjuntos: dict[str, dict], reabrir: Collection[date]) -> None:
    """Para antes de gravar qualquer dia se um dos pedidos não pode ser reaberto."""
    for dia in reabrir:
        if not (raiz / "dias" / f"{dia}.json").exists():
            raise PedidoInvalido(f"{dia} ainda não fechou: não há o que reabrir.")
        if faltas := lacunas(s, conjuntos, dia):
            raise PedidoInvalido(f"{dia} ainda tem lacuna: {' '.join(faltas)}")


def fechar(raiz: Path, commit: str, agora: datetime, montado_depois: bool = False, reabrir: Collection[date] = ()) -> list[Path]:
    """Fecha os dias prontos e grava as versões devidas; devolve os arquivos gravados.

    Duas execuções seguidas sem dado novo gravam na primeira e não mudam nada na segunda.
    Um dia de `reabrir` ganha a versão seguinte agora, se a página muda.
    """
    ctx = pagina.contexto(raiz, commit, agora.isoformat(timespec="seconds"))
    conjuntos = {c["conjunto"]: c for c in ctx.conjuntos}
    revisoes, cargas = _ler_revisoes(raiz), carga_por_dia(raiz)
    pasta, s, gravados = raiz / "dias", None, []
    if reabrir:
        s = carregar(raiz)
        _conferir_pedidos(raiz, s, conjuntos, reabrir)
    for d in pd.date_range(INICIO, agora.date() - timedelta(days=1), freq="D"):
        dia, arquivo = d.date(), pasta / f"{d:%Y-%m-%d}.json"
        atual = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else None
        if atual is None:
            versao = 1
            # Nenhum conjunto chegou ao dia: não há o que mostrar.
            if all((conjuntos[c]["cobre_ate"] or "") < str(dia) for c in CONJUNTOS):
                continue
        else:
            f = atual["fechamento"]
            versao = f["versao"] + 1 if dia in reabrir else proxima_versao(f, agora)
            pelo_calendario = versao is not None and dia not in reabrir
            corrigida = versao is None and carga_corrigida(atual, cargas.get(str(dia)))
            if corrigida or versao is None and conferido_aos_30(f) and revisao_relevante(revisoes, dia, f["fechado_em"]):
                versao = f["versao"] + 1
            if versao is None:
                continue
        s = s or carregar(raiz)
        faltas = lacunas(s, conjuntos, dia)
        if atual is None and faltas:
            sem_resposta = any(conjuntos[c]["situacao"] in SEM_RESPOSTA and (conjuntos[c]["cobre_ate"] or "") < str(dia) for c in CONJUNTOS)
            if sem_resposta or (agora.date() - dia).days < PRAZO:
                continue
        # Uma carga nova com falta não é correção: a página fica como está.
        if atual is not None and corrigida and faltas:
            continue
        novo = montar(ctx, s, dia)
        if impossiveis := valores.conferir(novo, s.limites):
            print(f"{dia} {'não fecha' if atual is None else 'não ganha versão'}: {valores.ForaDaRegra(impossiveis)}", file=sys.stderr)
            continue
        origem = "montado_depois" if montado_depois else "no_fechamento"
        novo["fechamento"] = {"versao": versao, "fechado_em": ctx.gerado_em, "origem": origem, "lacunas": faltas, "anteriores": []}
        if atual is not None:
            f = atual["fechamento"]
            frases = mudou(atual, novo)
            if not pelo_calendario and not frases:
                continue
            # O que mudou fica com a versão antiga: foi depois dela que mudou.
            novo["fechamento"] |= {"origem": f["origem"], "anteriores": [*f["anteriores"], {"versao": f["versao"], "fechado_em": f["fechado_em"], "mudou": frases} | ({"correcao": True} if f.get("correcao") else {})]}
            if corrigida:
                novo["fechamento"]["correcao"] = True
        pasta.mkdir(exist_ok=True)
        parcial = arquivo.with_suffix(".parcial")
        parcial.write_text(pagina.texto(novo), encoding="utf-8")
        parcial.replace(arquivo)
        gravados.append(arquivo)
    return gravados


def segurados(ctx: pagina.Contexto) -> list[tuple[str, str, str]]:
    """Os dias que não fecharam por causa do valor, e não por falta de dado: página, regra e valor.

    São dois casos: a carga e a geração não fecham, ou um valor é impossível. O dia que
    espera a publicação da fonte não entra, porque é o normal de toda manhã.
    """
    conjuntos = {c["conjunto"]: c for c in ctx.conjuntos}
    ate = min(c["cobre_ate"] or "" for n, c in conjuntos.items() if n in CONJUNTOS)
    abertos = [d.date() for d in pd.date_range(INICIO, ate, freq="D") if not (ctx.raiz / "dias" / f"{d:%Y-%m-%d}.json").exists()] if ate else []
    if not abertos:
        return []
    s, casos = carregar(ctx.raiz, desde=min(abertos)), []
    for dia in abertos:
        nome = f"SIN em {dia:%d/%m/%Y}"
        q = s.qualidade[(s.qualidade.data == pd.Timestamp(dia)) & s.qualidade.resolvido_em.isna()]
        for m in q[q.motivo == "não fecham"].itertuples():
            casos.append((nome, "carga e geração não fecham", f"{valores.br(m.valor, 0)} MWmed numa hora, com limite de {valores.br(m.referencia, 0)}"))
        if not lacunas(s, conjuntos, dia):
            casos += [(nome, a.regra, f"{a.item}: {a.valor}") for a in valores.conferir(montar(ctx, s, dia), s.limites)]
    return casos
