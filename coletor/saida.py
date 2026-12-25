"""Leitura e gravação das séries: um CSV e um Parquet por série e ano.

Cada arquivo traz dentro dele a licença, a atribuição, o método e o
apontamento para o manifesto: linhas de comentário no topo do CSV e
metadados chave-valor no Parquet. Um arquivo só é regravado quando o
conteúdo muda.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .fontes import NOTA_REVISAO, POR_ID
from .series import DATA, FUSO, INSTANTE, INTEIRO, NUMERO, TEXTO, Serie

BRASILIA = timezone(timedelta(hours=-3))  # sem horário de verão desde 2019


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
        NOTA_REVISAO,
        "Manifesto: " + "; ".join(f"manifesto/ons/{c}.json" for c in serie.conjuntos)
        + " (arquivos da fonte, com URL, SHA-256 e data e hora da coleta)",
        f"Horário: {FUSO}",
    ]
    return linhas


def caminho(raiz: Path, serie: Serie, ano: int, extensao: str) -> Path:
    return raiz / serie.pasta / f"{ano}.{extensao}"


def ler(raiz: Path, serie: Serie, ano: int) -> list[dict]:
    arquivo = caminho(raiz, serie, ano, "csv")
    if not arquivo.exists():
        return []
    texto = "".join(l for l in arquivo.read_text(encoding="utf-8").splitlines(keepends=True) if not l.startswith("#"))
    tipos = {c.nome: c.tipo for c in serie.colunas}
    return [{k: _ler_valor(v, tipos[k]) for k, v in linha.items()} for linha in csv.DictReader(io.StringIO(texto))]


def _ano(valor) -> int:
    return valor.year


def _ordenar(serie: Serie, linhas: list[dict]) -> list[dict]:
    return sorted(linhas, key=lambda l: tuple("" if l[k] is None else str(l[k]) for k in serie.chaves))


def texto_csv(serie: Serie, linhas: list[dict]) -> str:
    saida = io.StringIO()
    for linha in cabecalho(serie):
        saida.write(f"# {linha}\n")
    escritor = csv.writer(saida, lineterminator="\n")
    escritor.writerow(serie.nomes())
    for linha in _ordenar(serie, linhas):
        escritor.writerow([_formatar(linha.get(c.nome), c.tipo, c.casas) for c in serie.colunas])
    return saida.getvalue()


def _tabela(serie: Serie, linhas: list[dict]) -> pa.Table:
    tipos_arrow = {
        INSTANTE: pa.timestamp("s", tz="-03:00"),
        DATA: pa.date32(),
        NUMERO: pa.float64(),
        INTEIRO: pa.int64(),
        TEXTO: pa.string(),
    }
    ordenadas = _ordenar(serie, linhas)
    colunas = {}
    for c in serie.colunas:
        valores = [l.get(c.nome) for l in ordenadas]
        if c.tipo == INSTANTE:
            valores = [None if v is None else v.replace(tzinfo=BRASILIA) for v in valores]
        if c.tipo == NUMERO:
            valores = [None if v is None else round(v, c.casas) for v in valores]
        colunas[c.nome] = pa.array(valores, type=tipos_arrow[c.tipo])
    metadados = {
        "titulo": serie.titulo,
        "licenca": serie.licenca,
        "atribuicao": serie.atribuicao,
        "metodo": " ".join(serie.metodo),
        "nota_revisao": NOTA_REVISAO,
        "manifesto": "; ".join(f"manifesto/ons/{c}.json" for c in serie.conjuntos),
        "horario": FUSO,
    }
    return pa.table(colunas).replace_schema_metadata({k: v.encode("utf-8") for k, v in metadados.items()})


def gravar(raiz: Path, serie: Serie, ano: int, linhas: list[dict]) -> list[Path]:
    """Grava o ano da série se o conteúdo mudou; devolve os arquivos gravados."""
    novo = texto_csv(serie, linhas)
    csv_ = caminho(raiz, serie, ano, "csv")
    if csv_.exists() and csv_.read_text(encoding="utf-8") == novo:
        return []
    csv_.parent.mkdir(parents=True, exist_ok=True)
    csv_.write_text(novo, encoding="utf-8")
    parquet = caminho(raiz, serie, ano, "parquet")
    pq.write_table(_tabela(serie, linhas), parquet, compression="zstd")
    return [csv_, parquet]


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
    """Troca, nos arquivos anuais, as linhas do período [inicio, fim) pelas novas.

    É assim que um arquivo mensal ou anual da fonte atualiza só o seu período
    nas séries, sem apagar o resto do ano. Com escopo (por exemplo
    {"fonte": "eolica"}), só as linhas com esses valores são trocadas, para
    que duas fontes possam gravar na mesma série.
    """
    gravados: list[Path] = []
    por_ano: dict[int, list[dict]] = {}
    for linha in novas:
        por_ano.setdefault(_ano(linha[serie.coluna_tempo]), []).append(linha)
    for ano in anos(inicio, fim):
        mantidas = [l for l in ler(raiz, serie, ano) if not no_periodo(serie, l, inicio, fim, escopo)]
        linhas = mantidas + por_ano.get(ano, [])
        if linhas:
            gravados += gravar(raiz, serie, ano, linhas)
    return gravados
