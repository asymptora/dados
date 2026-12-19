"""Fichas de dados: um README.md por série, gerado das definições em series.py.

Gerar as fichas das definições garante que a ficha diga exatamente o que o
coletor grava. O CI confere que as fichas no repositório estão em dia.
"""

from __future__ import annotations

from pathlib import Path

from .fontes import NOTA_REVISAO, POR_ID
from .series import DESCRICOES, FUSO, SERIES, Serie


def ficha(serie: Serie) -> str:
    fontes = "\n".join(
        f"- ONS, {POR_ID[c].titulo}: [{c}]({POR_ID[c].pagina}), coletado desde {POR_ID[c].inicio:%m/%Y}"
        for c in serie.conjuntos
    )
    colunas = "\n".join(f"| `{c.nome}` | {DESCRICOES[c.nome]} |" for c in serie.colunas)
    metodo = "\n".join(f"- {m}" for m in serie.metodo)
    manifestos = ", ".join(f"[`manifesto/ons/{c}.json`](../../../manifesto/ons/{c}.json)" for c in serie.conjuntos)
    return f"""# {serie.titulo}

Arquivos: `AAAA.csv` e `AAAA.parquet`, um par por ano. O CSV traz no topo,
em linhas que começam com `#`, a licença, a atribuição e o método; o Parquet
traz o mesmo nos metadados.

## Fonte

{fontes}

Manifesto dos arquivos da fonte (URL, SHA-256, data e hora da coleta e o
anexo com o bruto na release mensal): {manifestos}.

## Licença

{serie.licenca}.

Atribuição: {serie.atribuicao}

## Colunas

| Coluna | Descrição |
|---|---|
{colunas}

Horário: {FUSO}

## Método

{metodo}

## Revisões

{NOTA_REVISAO} O histórico de cada valor é o histórico do git deste
repositório.
"""


def gerar(raiz: Path) -> list[Path]:
    gravados = []
    for serie in SERIES:
        destino = raiz / serie.pasta / "README.md"
        texto = ficha(serie)
        if destino.exists() and destino.read_text(encoding="utf-8") == texto:
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
        gravados.append(destino)
    return gravados


def desatualizadas(raiz: Path) -> list[str]:
    return [
        serie.pasta
        for serie in SERIES
        if not (raiz / serie.pasta / "README.md").exists()
        or (raiz / serie.pasta / "README.md").read_text(encoding="utf-8") != ficha(serie)
    ]
