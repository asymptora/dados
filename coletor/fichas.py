"""Fichas de dados: um README.md por série.

As séries do ONS têm a ficha gerada das definições em series.py. As da ANEEL
e da CCEE têm a ficha gerada do cabeçalho do próprio CSV (licença, atribuição,
método e colunas), porque os coletores delas escrevem o cabeçalho; assim a
ficha diz exatamente o que o arquivo traz. O CI confere que as fichas no
repositório estão em dia.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import saida
from .fontes import NOTA_REVISAO, POR_ID
from .series import FUSO, SERIES, Serie


PARQUET = "https://github.com/asymptora/dados/releases/tag/series-parquet"


def ficha(serie: Serie) -> str:
    fontes = "\n".join(
        f"- ONS, {POR_ID[c].titulo}: [{c}]({POR_ID[c].pagina}), coletado desde {POR_ID[c].inicio:%m/%Y}"
        for c in serie.conjuntos
    )
    colunas = "\n".join(f"| `{c.nome}` | {serie.descricao(c.nome)} |" for c in serie.colunas)
    metodo = "\n".join(f"- {m}" for m in serie.metodo)
    manifestos = ", ".join(f"[`manifesto/ons/{c}.json`](../../../manifesto/ons/{c}.json)" for c in serie.conjuntos)
    return f"""# {serie.titulo}

Arquivos: `AAAA/AAAA-MM.csv`, um por mês. O CSV traz no topo, em linhas que
começam com `#`, a licença, a atribuição e o método. O ano inteiro em Parquet,
`{serie.slug}-AAAA.parquet`, com as mesmas linhas e o mesmo texto nos metadados,
é anexo da versão [`series-parquet`]({PARQUET}).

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


@dataclass(frozen=True)
class SerieCsv:
    """Série cuja ficha sai do cabeçalho do CSV mais recente da pasta."""

    pasta: str
    #: A frase sobre os arquivos, que o cabeçalho não traz.
    arquivos: str
    #: Descrição de cada coluna do CSV; uma coluna sem descrição é erro.
    descricoes: tuple[tuple[str, str], ...]


SERIES_CSV = (
    SerieCsv(
        "series/aneel/continuidade-uf",
        "Arquivos: `AAAA.csv`, um por ano, sem Parquet.",
        (
            ("periodo", "`AAAA-MM` (mês), `AAAA` (ano civil) ou `AAAA-MM/AAAA-MM` (12 meses mais recentes)"),
            ("uf", "Sigla do estado"),
            ("regiao", "Região do estado: Norte, Nordeste, Centro-Oeste, Sudeste ou Sul"),
            ("meses", "Quantos meses entraram no período"),
            ("consumidores", "Consumidores do estado no mês; no ano e nos 12 meses, a média mensal"),
            ("dec_horas", "DEC apurado, em horas por consumidor"),
            ("fec_interrupcoes", "FEC apurado, em interrupções por consumidor"),
            ("dec_limite_horas", "Limite anual de DEC da ANEEL ponderado por consumidores; vazio no mês"),
            ("fec_limite_interrupcoes", "Limite anual de FEC da ANEEL ponderado por consumidores; vazio no mês"),
            ("consumidores_acima_dec", "Consumidores em conjuntos acima do limite anual de DEC; só no ano civil completo"),
            ("consumidores_acima_fec", "Consumidores em conjuntos acima do limite anual de FEC; só no ano civil completo"),
            ("qualidade", "completo ou suspeito, pelo número de consumidores do estado; um período é suspeito quando tem um mês suspeito"),
        ),
    ),
    SerieCsv(
        "series/aneel/gd-uf-fonte",
        "Arquivos: `AAAA.csv`, um por ano, sem Parquet.",
        (
            ("periodo", "Mês de referência do arquivo da ANEEL, `AAAA-MM`"),
            ("uf", "Sigla do estado"),
            ("regiao", "Região do estado: Norte, Nordeste, Centro-Oeste, Sudeste ou Sul"),
            ("fonte", "solar, eolica, termica, hidraulica ou outras (os demais tipos de geração)"),
            ("empreendimentos", "Número de empreendimentos ativos"),
            ("potencia_kw", "Potência instalada, em kW"),
            ("ucs_recebem_credito", "Unidades consumidoras que recebem os créditos"),
        ),
    ),
    SerieCsv(
        "series/ccee/pld-horario",
        "Arquivos: `AAAA/AAAA-MM.csv`, um por mês, sem Parquet.",
        (
            ("instante", "Início da hora, em horário de Brasília (UTC-03:00)"),
            ("submercado", "SE (Sudeste/Centro-Oeste), S (Sul), NE (Nordeste) ou N (Norte)"),
            ("pld_rs_mwh", "PLD horário, em R$/MWh"),
            ("qualidade", "completo, parcial ou suspeito; o motivo está em `qualidade/AAAA.csv`"),
        ),
    ),
)

#: Rótulos das linhas de comentário do cabeçalho que a ficha usa.
_ROTULOS = ("Fonte", "Licença", "Atribuição", "Método", "Qualidade", "Unidades", "Horário", "Estado")


def _cabecalho(csv: Path) -> tuple[str, dict[str, list[str]], list[str], list[str]]:
    """Título, linhas por rótulo, linhas sem rótulo e colunas do cabeçalho de um CSV."""
    titulo, rotuladas, soltas = "", {r: [] for r in _ROTULOS}, []
    with csv.open(encoding="utf-8") as arquivo:
        for linha in arquivo:
            linha = linha.rstrip("\n")
            if not linha.startswith("#"):
                return titulo, rotuladas, soltas, linha.split(",")
            texto = linha.lstrip("# ").strip()
            rotulo, _, resto = texto.partition(": ")
            if not titulo and texto.startswith("Asymptora, asymptora/dados: "):
                titulo = texto.removeprefix("Asymptora, asymptora/dados: ")
            elif rotulo in rotuladas and resto:
                rotuladas[rotulo].append(resto)
            else:
                soltas.append(texto)
    raise ValueError(f"{csv}: cabeçalho sem a linha de colunas")


def _mais_recente(raiz: Path, serie: SerieCsv) -> Path:
    pasta = raiz / serie.pasta
    # Mensais onde existem; as séries da ANEEL continuam com um arquivo por ano.
    if anos := saida.anos_gravados(pasta):
        return saida.arquivos(pasta, anos[-1])[-1]
    if not (anuais := sorted(pasta.glob("[0-9][0-9][0-9][0-9].csv"))):
        raise ValueError(f"{serie.pasta}: nenhum CSV")
    return anuais[-1]


def ficha_csv(raiz: Path, serie: SerieCsv) -> str:
    csv = _mais_recente(raiz, serie)
    titulo, r, soltas, colunas = _cabecalho(csv)
    descricoes = dict(serie.descricoes)
    sem = [c for c in colunas if c not in descricoes]
    if sem or not titulo or not r["Fonte"] or not r["Licença"] or not r["Atribuição"]:
        raise ValueError(f"{csv.relative_to(raiz)}: cabeçalho incompleto ou coluna sem descrição: {', '.join(sem) or 'título, fonte, licença ou atribuição'}")
    titulo = titulo[0].upper() + titulo[1:]
    lista = lambda linhas: "\n".join(f"- {l}" for l in linhas)
    colunas_md = "\n".join(f"| `{c}` | {descricoes[c]} |" for c in colunas)
    estado = f"\n\nEstado da coleta: {r['Estado'][0]}." if r["Estado"] else ""
    extras = [f"{rotulo}: {l}" for rotulo in ("Unidades", "Horário") for l in r[rotulo]]
    notas = f"\n\n{lista(extras)}" if extras else ""
    revisao = " ".join(soltas) or NOTA_REVISAO
    return f"""# {titulo}

{serie.arquivos}

O CSV traz no topo, em linhas que começam com `#`, a licença, a atribuição e
o método. Esta ficha é gerada desse cabeçalho.

## Fonte

- {r["Fonte"][0]}{estado}

## Licença

{r["Licença"][0]}.

Atribuição: {r["Atribuição"][0]}

## Colunas

| Coluna | Descrição |
|---|---|
{colunas_md}{notas}

## Método

{lista(r["Método"])}

## Revisões

{revisao} O histórico de cada valor é o histórico do git deste
repositório.
"""


def _todas(raiz: Path) -> list[tuple[str, str]]:
    """(pasta, texto da ficha) de todas as séries, do ONS e das lidas do CSV."""
    return [(s.pasta, ficha(s)) for s in SERIES] + [(s.pasta, ficha_csv(raiz, s)) for s in SERIES_CSV]


def gerar(raiz: Path) -> list[Path]:
    gravados = []
    for pasta, texto in _todas(raiz):
        destino = raiz / pasta / "README.md"
        if destino.exists() and destino.read_text(encoding="utf-8") == texto:
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
        gravados.append(destino)
    return gravados


def desatualizadas(raiz: Path) -> list[str]:
    return [
        pasta
        for pasta, texto in _todas(raiz)
        if not (raiz / pasta / "README.md").exists() or (raiz / pasta / "README.md").read_text(encoding="utf-8") != texto
    ]
