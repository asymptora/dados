"""Coletor do PLD horário da CCEE (conjunto PLD_HORARIO, #10).

O robots.txt de dadosabertos.ccee.org.br proíbe /api/ e pede 10 segundos entre
requisições. Por isso o coletor não usa a API CKAN: lê a página pública do
conjunto, tira dela o nome e o link de cada arquivo anual e baixa só os que
precisa, sempre com pelo menos 10 segundos entre um pedido e outro e com um
User-Agent que identifica a Asymptora e um contato.

Grava series/ccee/pld-horario/<ano>/<ano>-<mês>.csv (instante, submercado, PLD
em R$/MWh) e estado/ccee.json. O estado guarda o SHA-256 de cada arquivo da fonte: um
arquivo igual ao da coleta anterior não é reescrito, e sem mudança não há
commit. Falha da CCEE nunca interrompe a coleta do ONS.

Antes de gravar, cada arquivo é conferido: 24 horas e quatro submercados em
todo dia, e cada valor entre o piso e o teto horário do ano
(referencias/limites-pld.csv). Uma página sem os arquivos esperados também é
falha: não dá para dizer que a fonte não atualizou.

O original de cada versão vai para a release do mês (originais.py). Um ano cujo
original ainda não foi guardado é baixado de novo, uma vez. Por essa regra, o
arquivo de um ano novo entra assim que aparece na página: o PLD de 1º de
janeiro sai em 31 de dezembro. A CCEE cria esse arquivo antes, só com o
cabeçalho; até o primeiro dado, ele não é falha nem impede a coleta do ano
corrente.
"""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import re
import time
import urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable

from . import originais, saida
from .esquema import ErroDeEsquema
from .estado import BRASILIA
from .series import NOTA_QUALIDADE

PAGINA = "https://dadosabertos.ccee.org.br/dataset/pld_horario"
AGENTE = "Asymptora-dados/1.0 (+https://www.asymptora.com; higor@asymptora.com)"
#: Crawl-Delay do robots.txt do portal, em segundos.
INTERVALO = 10.0
PRIMEIRO_ANO = 2021
SUBMERCADO = {"SUDESTE": "SE", "SUL": "S", "NORDESTE": "NE", "NORTE": "N"}

COLUNAS_DA_FONTE = ["MES_REFERENCIA", "SUBMERCADO", "PERIODO_COMERCIALIZACAO", "DIA", "HORA", "PLD_HORA"]

CABECALHO = [
    "# Asymptora, asymptora/dados: PLD horário por submercado",
    f"# Fonte: CCEE, PLD horário ({PAGINA})",
    "# Licença: Creative Commons Atribuição 4.0 Internacional (CC BY 4.0), conforme o portal de dados abertos da CCEE",
    "# Atribuição: Fonte: CCEE, Dados Abertos (dadosabertos.ccee.org.br)",
    "# Método: valores da fonte, sem transformação: um PLD por hora e submercado (SUDESTE = SE, que inclui o Centro-Oeste; SUL = S; NORDESTE = NE; NORTE = N).",
    "# Método: o PLD é calculado pela CCEE a partir do CMO e limitado pelo piso e pelos tetos definidos pela ANEEL para cada ano.",
    f"# Qualidade: {NOTA_QUALIDADE}",
    "# Valores sujeitos a revisão pela fonte.",
    "# Estado: estado/ccee.json (arquivo da fonte, URL, SHA-256 e data e hora da coleta)",
    "# Horário: Brasília (UTC-03:00); cada instante marca o início da hora.",
]
COLUNAS = ["instante", "submercado", "pld_rs_mwh", "qualidade"]
PASTA = Path("series/ccee/pld-horario")
#: Limites do PLD por ano, com o ato da ANEEL que fixou cada um.
LIMITES = Path(__file__).resolve().parent.parent / "referencias" / "limites-pld.csv"


def obter(url: str) -> bytes:
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(pedido, timeout=120) as resposta:
        return resposta.read()


def arquivos(pagina: str) -> dict[int, str]:
    """Ano -> link de download dos arquivos pld_horario_<ano> da página do conjunto."""
    achados: dict[int, str] = {}
    # Cada item tem listas internas; corta pelo início do próximo item.
    for item in pagina.split('<li class="resource-item"')[1:]:
        titulo = re.search(r'title="pld_horario_(\d{4})\s*"', item)
        link = re.search(r'href="(https://pda-download\.ccee\.org\.br/[^"]+)"', item)
        if titulo and link:
            achados[int(titulo.group(1))] = html.unescape(link.group(1))
    return achados


def so_cabecalho(conteudo: bytes) -> bool:
    """O arquivo tem o cabeçalho da fonte e nenhuma linha de dado."""
    return list(csv.reader(io.StringIO(conteudo.decode("iso-8859-2")), delimiter=";")) == [COLUNAS_DA_FONTE]


def linhas(conteudo: bytes) -> list[list[str]]:
    """Converte o CSV da CCEE em linhas da série, ordenadas por instante e submercado."""
    texto = conteudo.decode("iso-8859-2")
    saida = []
    for n, r in enumerate(csv.DictReader(io.StringIO(texto), delimiter=";"), start=2):
        try:
            mes = r["MES_REFERENCIA"].strip('"')
            instante = datetime(int(mes[:4]), int(mes[4:6]), int(r["DIA"]), int(r["HORA"]))
            saida.append([f"{instante:%Y-%m-%dT%H:%M}-03:00", SUBMERCADO[r["SUBMERCADO"].strip().upper()], f"{float(r['PLD_HORA']):.2f}"])
        except (KeyError, TypeError, ValueError, AttributeError) as erro:
            raise ErroDeEsquema(f"PLD da CCEE, linha {n}: {type(erro).__name__}: {erro}") from None
    ordem = {s: i for i, s in enumerate(["N", "NE", "S", "SE"])}
    saida.sort(key=lambda l: (l[0], ordem[l[1]]))
    return saida


def limites(caminho: Path = LIMITES) -> dict[int, tuple[float, float]]:
    """Ano -> (piso, teto horário) do PLD, em R$/MWh."""
    corpo = (l for l in caminho.read_text(encoding="utf-8").splitlines() if not l.startswith("#"))
    return {int(r["ano"]): (float(r["piso"]), float(r["teto_horario"])) for r in csv.DictReader(corpo)}


def conferir(dados: list[list[str]], ano: int) -> None:
    """Levanta ErroDeEsquema se um dia não tem 24 horas nos quatro submercados,
    ou se um valor sai do piso e do teto horário do ano."""
    if not dados:
        raise ErroDeEsquema(f"PLD de {ano}: arquivo sem linhas")
    if ano not in (faixas := limites()):
        raise ErroDeEsquema(f"PLD de {ano}: faltam o piso e o teto do ano em referencias/limites-pld.csv")
    piso, teto = faixas[ano]
    por_dia: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for instante, sub, valor in dados:
        if int(instante[:4]) != ano:
            raise ErroDeEsquema(f"PLD de {ano}: linha de outro ano, {instante}")
        if not piso <= float(valor) <= teto:
            raise ErroDeEsquema(f"PLD de {ano}: {valor} em {instante}, {sub}, fora do piso ({piso:.2f}) e do teto horário ({teto:.2f})")
        por_dia[instante[:10]].append((instante[11:13], sub))
    completo = sorted((f"{h:02d}", s) for h in range(24) for s in SUBMERCADO.values())
    for dia, horas in por_dia.items():
        if sorted(horas) != completo:
            raise ErroDeEsquema(f"PLD de {ano}: {dia} com {len(set(horas))} de 96 valores (24 horas em quatro submercados), {len(horas) - len(set(horas))} repetidos")


def carregar(raiz: Path) -> dict:
    caminho = raiz / "estado" / "ccee.json"
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else {"arquivos": {}}


def ler(raiz: Path, anos: Iterable[int] | None = None) -> list[dict]:
    """As linhas gravadas do PLD, com os nomes de coluna das outras séries."""
    linhas_ = []
    existentes = [a for a in saida.anos_gravados(raiz / PASTA) if anos is None or a in anos]
    for arquivo in (p for ano in existentes for p in saida.arquivos(raiz / PASTA, ano)):
        for r in csv.DictReader(l for l in arquivo.read_text(encoding="utf-8").splitlines() if not l.startswith("#")):
            instante = datetime.strptime(r["instante"][:16], "%Y-%m-%dT%H:%M")
            linhas_.append({"instante": instante, "subsistema": r["submercado"], "pld_rs_mwh": float(r["pld_rs_mwh"])})
    return linhas_


def gravar(raiz: Path, ano: int, dados: list[list[str]]) -> None:
    """Um CSV por mês; só reescreve o mês que mudou.

    A qualidade é sempre "completo": conferir() recusa o arquivo em que um dia
    não tem as 24 horas nos quatro submercados ou um valor sai dos limites.
    """
    por_mes: dict[str, list[list[str]]] = defaultdict(list)
    for linha in dados:
        por_mes[linha[0][:7]].append([*linha, "completo"])
    pasta = raiz / PASTA / f"{ano}"
    pasta.mkdir(parents=True, exist_ok=True)
    for mes, linhas_ in por_mes.items():
        corpo = io.StringIO()
        escritor = csv.writer(corpo, lineterminator="\n")
        escritor.writerow(COLUNAS)
        escritor.writerows(linhas_)
        destino, texto = pasta / f"{mes}.csv", "\n".join(CABECALHO) + "\n" + corpo.getvalue()
        if not destino.exists() or destino.read_text(encoding="utf-8") != texto:
            destino.write_text(texto, encoding="utf-8")


def coletar(
    raiz: Path,
    agora: datetime,
    carga_inicial: bool = False,
    obter: Callable[[str], bytes] = obter,
    esperar: Callable[[float], None] = time.sleep,
) -> dict:
    """Baixa o ano corrente (e o anterior em janeiro; todos na carga inicial)."""
    local = agora.astimezone(BRASILIA)
    estado = carregar(raiz)
    links = arquivos(obter(PAGINA).decode("utf-8"))
    anos = sorted(a for a in links if a >= PRIMEIRO_ANO) if carga_inicial else [a for a in {local.year, local.year - (local.month == 1)} if a in links]
    if not anos:
        raise ErroDeEsquema(f"{PAGINA}: nenhum arquivo pld_horario de {local.year} na página do conjunto")
    sem_original = {a for a in links if a >= PRIMEIRO_ANO and not estado["arquivos"].get(f"pld_horario_{a}", {}).get("anexo")}
    # Todos são conferidos antes de gravar o primeiro.
    novos: list[tuple[int, str, list[list[str]]]] = []
    anexos: dict[int, dict] = {}
    sem_dado: list[int] = []
    for ano in sorted({*anos, *sem_original}):
        esperar(INTERVALO)
        conteudo = obter(links[ano])
        sha = hashlib.sha256(conteudo).hexdigest()
        igual = estado["arquivos"].get(f"pld_horario_{ano}", {}).get("sha256") == sha
        if igual and ano not in sem_original:
            continue
        # Só vale para um ano que nunca teve dado: um arquivo que perdeu as linhas é falha.
        if ano >= local.year and f"pld_horario_{ano}" not in estado["arquivos"] and so_cabecalho(conteudo):
            sem_dado.append(ano)
            continue
        if not igual:
            dados = linhas(conteudo)
            conferir(dados, ano)
            novos.append((ano, sha, dados))
        anexos[ano] = {"bytes": len(conteudo), **originais.guardar(raiz, agora, f"pld_horario_{ano}.csv", conteudo, sha)}
    mudou = []
    for ano, sha, dados in novos:
        gravar(raiz, ano, dados)
        estado["arquivos"][f"pld_horario_{ano}"] = {"url": links[ano], "sha256": sha, "coletado_em": local.isoformat(timespec="seconds")}
        mudou.append(ano)
    for ano, anexo in anexos.items():
        estado["arquivos"][f"pld_horario_{ano}"] |= anexo
    if anexos:
        ultimo = saida.arquivos(raiz / PASTA, max(int(n[-4:]) for n in estado["arquivos"]))[-1]
        fim = ultimo.read_text(encoding="utf-8").rstrip("\n").rsplit("\n", 1)[-1].split(",")[0]
        estado["cobre_ate"] = fim[:10]
        estado["fonte"] = PAGINA
        estado["licenca"] = "CC BY 4.0"
        (raiz / "estado").mkdir(exist_ok=True)
        (raiz / "estado" / "ccee.json").write_text(json.dumps(estado, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"mudou": bool(mudou), "anos": mudou, "sem_dado": sem_dado, "cobre_ate": estado.get("cobre_ate"), "originais": [a["anexo"] for a in anexos.values()]}
