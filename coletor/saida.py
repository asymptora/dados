"""Leitura e gravação das séries: um CSV por série e mês, AAAA/AAAA-MM.csv.

Cada arquivo traz dentro dele a licença, a atribuição, o método e o
apontamento para o manifesto, em linhas de comentário no topo. Um arquivo só
é regravado quando o conteúdo muda. O Parquet anual não fica no git: sai das
mesmas linhas, em parquet.py.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta
from pathlib import Path

from .fontes import NOTA_REVISAO, POR_ID
from .series import DATA, FUSO, INSTANTE, INTEIRO, NOTA_QUALIDADE, NUMERO, Serie


def _formatar(valor, tipo: str, casas: int) -> str:
    if valor is None:
        return ""
    if tipo == INSTANTE:
        return valor.strftime("%Y-%m-%dT%H:%M") + "-03:00"
    if tipo == DATA:
        return valor.isoformat()
    if tipo == NUMERO:
        texto = f"{valor:.{casas}f}"
        return texto[1:] if texto.startswith("-") and float(texto) == 0 else texto
    if tipo == INTEIRO:
        return str(int(valor))
    return str(valor)


def _ler_valor(texto: str, tipo: str):
    if texto == "":
        return None
    if tipo == INSTANTE:
        return datetime.strptime(texto[:16], "%Y-%m-%dT%H:%M")
    if tipo == DATA:
        return date.fromisoformat(texto)
    if tipo == NUMERO:
        return float(texto)
    if tipo == INTEIRO:
        return int(texto)
    return texto


def cabecalho(serie: Serie) -> list[str]:
    linhas = [
        f"Asymptora, asymptora/dados: {serie.titulo}",
        "Fonte: " + "; ".join(f"ONS, {POR_ID[c].titulo} ({POR_ID[c].pagina})" for c in serie.conjuntos),
        f"Licença: {serie.licenca}",
        f"Atribuição: {serie.atribuicao}",
    ]
    linhas += [f"Método: {m}" for m in serie.metodo]
    linhas += [
        f"Qualidade: {NOTA_QUALIDADE}",
        NOTA_REVISAO,
        "Manifesto: " + "; ".join(f"manifesto/ons/{c}.json" for c in serie.conjuntos)
        + " (arquivos da fonte, com URL, SHA-256 e data e hora da coleta)",
        f"Horário: {FUSO}",
    ]
    return linhas


def caminho(raiz: Path, serie: Serie, ano: int, mes: int) -> Path:
    return raiz / serie.pasta / f"{ano}" / f"{ano}-{mes:02d}.csv"


def arquivos(pasta: Path, ano: int) -> list[Path]:
    """Os arquivos mensais de um ano numa pasta de série, em ordem."""
    return sorted((pasta / f"{ano}").glob(f"{ano}-[0-9][0-9].csv"))


def anos_gravados(pasta: Path) -> list[int]:
    return sorted(int(p.name) for p in pasta.glob("[0-9][0-9][0-9][0-9]") if arquivos(pasta, int(p.name)))


def ler_arquivo(serie: Serie, arquivo: Path) -> list[dict]:
    texto = "".join(l for l in arquivo.read_text(encoding="utf-8").splitlines(keepends=True) if not l.startswith("#"))
    tipos = {c.nome: c.tipo for c in serie.colunas}
    return [{k: _ler_valor(v, tipos[k]) for k, v in linha.items()} for linha in csv.DictReader(io.StringIO(texto))]


def ler(raiz: Path, serie: Serie, ano: int) -> list[dict]:
    return [l for arquivo in arquivos(raiz / serie.pasta, ano) for l in ler_arquivo(serie, arquivo)]


def ordenar(serie: Serie, linhas: list[dict]) -> list[dict]:
    return sorted(linhas, key=lambda l: tuple("" if l[k] is None else str(l[k]) for k in serie.chaves))


def texto_csv(serie: Serie, linhas: list[dict]) -> str:
    saida = io.StringIO()
    for linha in cabecalho(serie):
        saida.write(f"# {linha}\n")
    escritor = csv.writer(saida, lineterminator="\n")
    escritor.writerow(serie.nomes())
    for linha in ordenar(serie, linhas):
        escritor.writerow([_formatar(linha.get(c.nome), c.tipo, c.casas) for c in serie.colunas])
    return saida.getvalue()


def gravar(raiz: Path, serie: Serie, ano: int, linhas: list[dict]) -> list[Path]:
    """Grava os meses do ano cujo conteúdo mudou; devolve os arquivos gravados.

    Um mês que já tinha arquivo e ficou sem linhas continua, só com o
    cabeçalho: um dia sem corte é possível, e o arquivo não some.
    """
    por_mes: dict[int, list[dict]] = {int(p.stem[5:]): [] for p in arquivos(raiz / serie.pasta, ano)}
    for linha in linhas:
        por_mes.setdefault(linha[serie.coluna_tempo].month, []).append(linha)
    gravados = []
    for mes, do_mes in sorted(por_mes.items()):
        destino, novo = caminho(raiz, serie, ano, mes), texto_csv(serie, do_mes)
        if destino.exists() and destino.read_text(encoding="utf-8") == novo:
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(novo, encoding="utf-8")
        gravados.append(destino)
    return gravados


def no_periodo(serie: Serie, linha: dict, inicio: datetime, fim: datetime, escopo: dict | None = None) -> bool:
    valor = linha[serie.coluna_tempo]
    momento = valor if isinstance(valor, datetime) else datetime(valor.year, valor.month, valor.day)
    return inicio <= momento < fim and all(linha.get(k) == v for k, v in (escopo or {}).items())


def anos(inicio: datetime, fim: datetime) -> range:
    return range(inicio.year, (fim - timedelta(seconds=1)).year + 1)


def ler_periodo(raiz: Path, serie: Serie, inicio: datetime, fim: datetime, escopo: dict | None = None) -> list[dict]:
    """As linhas gravadas no período [inicio, fim), no escopo."""
    return [l for ano in anos(inicio, fim) for l in ler(raiz, serie, ano) if no_periodo(serie, l, inicio, fim, escopo)]


def como_gravada(serie: Serie, linha: dict) -> dict:
    """A linha com as casas decimais e os tipos com que volta do CSV."""
    return {c.nome: _ler_valor(_formatar(linha.get(c.nome), c.tipo, c.casas), c.tipo) for c in serie.colunas}


def substituir_periodo(
    raiz: Path,
    serie: Serie,
    inicio: datetime,
    fim: datetime,
    novas: list[dict],
    escopo: dict | None = None,
) -> list[Path]:
    """Troca, nos arquivos da série, as linhas do período [inicio, fim) pelas novas.

    É assim que um arquivo mensal ou anual da fonte atualiza só o seu período
    nas séries, sem apagar o resto do ano. Com escopo (por exemplo
    {"fonte": "eolica"}), só as linhas com esses valores são trocadas, para
    que duas fontes possam gravar na mesma série.
    """
    gravados: list[Path] = []
    por_ano: dict[int, list[dict]] = {}
    for linha in novas:
        por_ano.setdefault(linha[serie.coluna_tempo].year, []).append(linha)
    for ano in anos(inicio, fim):
        mantidas = [l for l in ler(raiz, serie, ano) if not no_periodo(serie, l, inicio, fim, escopo)]
        linhas = mantidas + por_ano.get(ano, [])
        if linhas:
            gravados += gravar(raiz, serie, ano, linhas)
    return gravados
