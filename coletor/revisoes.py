"""O que a fonte mudou depois de publicado (pasta revisoes/).

- revisoes/AAAA.csv: uma linha por arquivo da fonte, série e grandeza, a cada
  coleta que troca valores de dias já coletados. AAAA é o ano em que a mudança
  foi percebida. Um dia novo no fim da série não é revisão; um dia que faltava
  no meio dela é.
- revisoes/cortes-por-dia.csv: cada valor que o corte de um dia de operação já
  teve, um registro quando o valor muda, na energia não gerada e na final. O primeiro de cada dia é a primeira
  publicação vista aqui; por isso o arquivo começa em 19/12/2026, o primeiro
  dia de operação acompanhado desde a publicação.
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from . import saida
from . import series as s

COLUNAS = [
    "detectada_em", "conjunto", "serie", "arquivo", "sha_antes", "sha_depois", "primeiro_dia", "ultimo_dia",
    "dias_alterados", "grandeza", "soma_antes", "soma_depois", "maior_diferenca", "relevante",
]
CABECALHO = [
    "# Asymptora, asymptora/dados: revisões da fonte em dias já coletados",
    "# Fonte: comparação entre duas versões do mesmo arquivo do ONS (sha_antes e sha_depois, em manifesto/ons/ e nas releases dados-AAAA-MM)",
    "# Licença: Creative Commons Atribuição 4.0 Internacional (CC BY 4.0), Asymptora",
    "# Atribuição: Asymptora, a partir de dados do ONS. Fonte: ONS, Dados Abertos (dados.ons.org.br)",
    "# Método: dias_alterados conta os dias, já cobertos pela coleta anterior, em que a grandeza mudou; soma_antes e soma_depois somam as linhas só desses dias.",
    "# Método: maior_diferenca é a maior mudança, em módulo, de uma linha da série, na unidade da grandeza; uma linha que não existia conta como zero.",
    "# Método: relevante: sim quando muda mais de 1% do total de um mês ou mais de 0,5 ponto percentual da energia armazenada, fora dos últimos 7 dias; vazio nos registros anteriores a 27/12/2026.",
    "# Horário: Brasília (UTC-03:00).",
]

COLUNAS_CORTES = ["data", "fonte", "coletado_em", "valor_mwh", "commit", "valor_final_mwh"]
CABECALHO_CORTES = [
    "# Asymptora, asymptora/dados: cada valor já publicado do corte eólico e solar, por dia de operação",
    "# Fonte: ONS, restrição de operação por constrained-off (series/ons/cortes-horario), em coletas sucessivas",
    "# Licença: Creative Commons Atribuição 4.0 Internacional (CC BY 4.0), Asymptora",
    "# Atribuição: Asymptora, a partir de dados do ONS. Fonte: ONS, Dados Abertos (dados.ons.org.br)",
    "# Método: valor_mwh soma energia_nao_gerada_mwh; valor_final_mwh, energia_nao_gerada_final_mwh, vazio quando a fonte deixou uma meia hora sem o valor final.",
    "# Método: um registro quando um dos dois totais do dia e da fonte muda. O primeiro de cada dia é a primeira publicação vista por esta coleta.",
    "# Método: commit: o commit deste repositório que trouxe o valor, nos registros refeitos a partir do histórico; vazio nos gravados pela própria coleta.",
    "# Método: o ONS publica a energia final desde 23/12/2026; antes, valor_final_mwh fica vazio. Nos registros de antes desta coluna, ele foi calculado depois: até 26/12/2026, dos originais que cada coleta guardou na release dados-2026-12; de 27/12 em diante, das séries dela.",
    "# Horário: Brasília (UTC-03:00).",
]
#: Primeiro dia de operação acompanhado desde a primeira publicação.
INICIO_CORTES = date(2026, 12, 19)

# Uma revisão é relevante, e abre uma issue, quando muda mais de 1% do total de
# um mês ou mais de 0,5 ponto percentual da energia armazenada de um dia. Os
# últimos dias ficam fora: o ONS consolida os cortes deles em toda coleta.
LIMITE_MES = 0.01
LIMITE_EAR = 0.5
DIAS_EM_CONSOLIDACAO = 7


def _dia(linha: dict, serie: s.Serie) -> date:
    valor = linha[serie.coluna_tempo]
    return valor.date() if isinstance(valor, datetime) else valor


def _numeros(serie: s.Serie) -> list[s.Coluna]:
    return [c for c in serie.colunas if c.tipo == s.NUMERO and not c.derivada]


def comparar(serie: s.Serie, antes: list[dict], depois: list[dict], hoje: date) -> tuple[list[dict], list[str]]:
    """Mudanças entre duas versões do mesmo período da série: uma por grandeza,
    e os motivos das que são relevantes. `depois` já vem com as casas da série."""
    if not antes:
        return [], []
    ultimo = max(_dia(l, serie) for l in antes)
    a = {tuple(l[k] for k in serie.chaves): l for l in antes}
    b = {tuple(l[k] for k in serie.chaves): l for l in depois if _dia(l, serie) <= ultimo}
    mudancas, motivos = [], []
    for coluna in _numeros(serie):
        diferencas: dict[date, float] = {}
        for chave in a.keys() | b.keys():
            va, vb = (x[chave].get(coluna.nome) if chave in x else None for x in (a, b))
            if va != vb:
                dia = _dia(a.get(chave) or b[chave], serie)
                diferencas[dia] = max(diferencas.get(dia, 0.0), abs((vb or 0.0) - (va or 0.0)))
        if not diferencas:
            continue

        def soma(linhas: dict, dias) -> float:
            return sum(l[coluna.nome] or 0.0 for l in linhas.values() if _dia(l, serie) in dias)

        relevantes = _relevantes(serie, coluna, a, b, {d: v for d, v in diferencas.items() if (hoje - d).days > DIAS_EM_CONSOLIDACAO})
        motivos += relevantes
        mudancas.append(
            {
                "serie": serie.slug,
                "primeiro_dia": min(diferencas).isoformat(),
                "ultimo_dia": max(diferencas).isoformat(),
                "dias_alterados": len(diferencas),
                "grandeza": coluna.nome,
                "soma_antes": round(soma(a, diferencas), coluna.casas),
                "soma_depois": round(soma(b, diferencas), coluna.casas),
                "maior_diferenca": round(max(diferencas.values()), coluna.casas),
                "relevante": "sim" if relevantes else "não",
            }
        )
    return mudancas, motivos


def _br(valor: float, casas: int) -> str:
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def _relevantes(serie: s.Serie, coluna: s.Coluna, a: dict, b: dict, diferencas: dict[date, float]) -> list[str]:
    if not diferencas:
        return []
    if serie.slug == s.CORTES_USINA_DIARIO.slug:
        return []  # o mesmo total de cortes-horario, que já responde por ele
    if serie.slug == s.EAR_DIARIO.slug:
        if coluna.nome != "ear_percentual" or max(diferencas.values()) <= LIMITE_EAR:
            return []
        dia = max(diferencas, key=diferencas.get)
        return [f"{serie.slug}, ear_percentual: até {_br(diferencas[dia], 2)} pontos percentuais, em {dia:%d/%m/%Y}; {len(diferencas)} dias"]
    meses: dict[tuple[int, int], list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    alterados = {(d.year, d.month) for d in diferencas}
    for k, linhas in enumerate((a, b)):
        for l in linhas.values():
            dia = _dia(l, serie)
            valor = l[coluna.nome] or 0.0
            if (dia.year, dia.month) not in alterados:
                continue
            if k == 0:
                meses[dia.year, dia.month][2] += abs(valor)
            if dia in diferencas:
                meses[dia.year, dia.month][k] += valor
    fortes = []
    for (ano, mes), (antes, depois, total) in sorted(meses.items()):
        if (total == 0 and depois) or (total and abs(depois - antes) / total > LIMITE_MES):
            fortes.append((f"{mes:02d}/{ano}", (depois - antes) / total if total else 1.0))
    if not fortes:
        return []
    mes, maior = max(fortes, key=lambda x: abs(x[1]))
    return [f"{serie.slug}, {coluna.nome}: {len(fortes)} {'mês mudou' if len(fortes) == 1 else 'meses mudaram'} mais de 1%; o maior, {mes}, {_br(100 * maior, 1)}%"]


def _corpo(caminho: Path) -> list[dict]:
    if not caminho.exists():
        return []
    return list(csv.DictReader(l for l in caminho.read_text(encoding="utf-8").splitlines() if not l.startswith("#")))


def _gravar(caminho: Path, cabecalho: list[str], colunas: list[str], linhas: list[dict]) -> Path:
    corpo = io.StringIO()
    escritor = csv.DictWriter(corpo, colunas, lineterminator="\n")
    escritor.writeheader()
    escritor.writerows(linhas)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text("\n".join(cabecalho) + "\n" + corpo.getvalue(), encoding="utf-8")
    return caminho


def registrar(raiz: Path, novas: list[dict], detectada_em: datetime) -> Path | None:
    """Acrescenta as mudanças ao arquivo do ano em que foram percebidas."""
    if not novas:
        return None
    caminho = raiz / "revisoes" / f"{detectada_em.year}.csv"
    quando = detectada_em.isoformat(timespec="seconds")
    return _gravar(caminho, CABECALHO, COLUNAS, _corpo(caminho) + [{"detectada_em": quando, **n} for n in novas])


#: MWh cortados por (dia, fonte): a energia não gerada e a final.
Totais = dict[tuple[str, str], tuple[float, float | None]]


def totais_por_dia(linhas: list[dict]) -> Totais:
    """Os totais das linhas de cortes-horario, desde INICIO_CORTES. O final fica vazio se falta em uma linha."""
    total: dict[tuple[str, str], list[list[float | None]]] = defaultdict(lambda: [[], []])
    for l in linhas:
        if l["instante"].date() >= INICIO_CORTES:
            valores, finais = total[l["instante"].date().isoformat(), l["fonte"]]
            valores.append(l["energia_nao_gerada_mwh"] or 0.0)
            finais.append(l["energia_nao_gerada_final_mwh"])
    return {k: (round(sum(v), 3), None if None in f else round(sum(f), 3)) for k, (v, f) in total.items()}


def acrescentar(historico: list[dict], totais: Totais, coletado_em: str, commit: str = "") -> list[dict]:
    """Registros novos: os totais que diferem do último registro do dia e da fonte."""

    def numero(texto) -> float | None:
        return None if texto in ("", None) else float(texto)

    ultimo = {(l["data"], l["fonte"]): (numero(l["valor_mwh"]), numero(l["valor_final_mwh"])) for l in historico}
    return [
        {"data": dia, "fonte": fonte, "coletado_em": coletado_em, "valor_mwh": valor, "commit": commit, "valor_final_mwh": final}
        for (dia, fonte), (valor, final) in sorted(totais.items())
        if ultimo.get((dia, fonte)) != (valor, final)
    ]


def registrar_cortes(raiz: Path, coletado_em: datetime) -> Path | None:
    """Atualiza cortes-por-dia.csv com os totais das séries gravadas."""
    totais: Totais = {}
    for ano in (coletado_em.year - 1, coletado_em.year):
        if ano >= INICIO_CORTES.year:
            totais |= totais_por_dia(saida.ler(raiz, s.CORTES_HORARIO, ano))
    caminho = raiz / "revisoes" / "cortes-por-dia.csv"
    historico = _corpo(caminho)
    novos = acrescentar(historico, totais, coletado_em.isoformat(timespec="seconds"))
    if not novos:
        return None
    return _gravar(caminho, CABECALHO_CORTES, COLUNAS_CORTES, sorted(historico + novos, key=lambda l: (l["data"], l["fonte"], l["coletado_em"])))
