"""Coletor do PLD horário da CCEE (conjunto PLD_HORARIO, #10).

O robots.txt de dadosabertos.ccee.org.br proíbe /api/ e pede 10 segundos entre
requisições. Por isso o coletor não usa a API CKAN: lê a página pública do
conjunto, tira dela o nome e o link de cada arquivo anual e baixa só os que
precisa, sempre com pelo menos 10 segundos entre um pedido e outro e com um
User-Agent que identifica a Asymptora e um contato.

Grava series/ccee/pld-horario/<ano>.csv (instante, submercado, PLD em R$/MWh)
e estado/ccee.json. O estado guarda o SHA-256 de cada arquivo da fonte: um
arquivo igual ao da coleta anterior não é reescrito, e sem mudança não há
commit. Falha da CCEE nunca interrompe a coleta do ONS.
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
from datetime import datetime
from pathlib import Path
from typing import Callable

from .estado import BRASILIA

PAGINA = "https://dadosabertos.ccee.org.br/dataset/pld_horario"
AGENTE = "Asymptora-dados/1.0 (+https://www.asymptora.com; higor@asymptora.com)"
#: Crawl-Delay do robots.txt do portal, em segundos.
INTERVALO = 10.0
PRIMEIRO_ANO = 2021
SUBMERCADO = {"SUDESTE": "SE", "SUL": "S", "NORDESTE": "NE", "NORTE": "N"}

CABECALHO = [
    "# Asymptora, asymptora/dados: PLD horário por submercado",
    f"# Fonte: CCEE, PLD horário ({PAGINA})",
    "# Licença: Creative Commons Atribuição 4.0 Internacional (CC BY 4.0), conforme o portal de dados abertos da CCEE",
    "# Atribuição: Fonte: CCEE, Dados Abertos (dadosabertos.ccee.org.br)",
    "# Método: valores da fonte, sem transformação: um PLD por hora e submercado (SUDESTE = SE, que inclui o Centro-Oeste; SUL = S; NORDESTE = NE; NORTE = N).",
    "# Método: o PLD é calculado pela CCEE a partir do CMO e limitado pelo piso e pelos tetos definidos pela ANEEL para cada ano.",
    "# Valores sujeitos a revisão pela fonte.",
    "# Estado: estado/ccee.json (arquivo da fonte, URL, SHA-256 e data e hora da coleta)",
    "# Horário: Brasília (UTC-03:00); cada instante marca o início da hora.",
]
COLUNAS = ["instante", "submercado", "pld_rs_mwh"]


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


def linhas(conteudo: bytes) -> list[list[str]]:
    """Converte o CSV da CCEE em linhas da série, ordenadas por instante e submercado."""
    texto = conteudo.decode("iso-8859-2")
    saida = []
    for r in csv.DictReader(io.StringIO(texto), delimiter=";"):
        mes, dia, hora = r["MES_REFERENCIA"].strip('"'), int(r["DIA"]), int(r["HORA"])
        sub = SUBMERCADO[r["SUBMERCADO"].strip().upper()]
        instante = f"{mes[:4]}-{mes[4:6]}-{dia:02d}T{hora:02d}:00-03:00"
        saida.append([instante, sub, f"{float(r['PLD_HORA']):.2f}"])
    ordem = {s: i for i, s in enumerate(["N", "NE", "S", "SE"])}
    saida.sort(key=lambda l: (l[0], ordem[l[1]]))
    return saida


def carregar(raiz: Path) -> dict:
    caminho = raiz / "estado" / "ccee.json"
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else {"arquivos": {}}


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
    mudou = []
    for ano in sorted(anos):
        esperar(INTERVALO)
        conteudo = obter(links[ano])
        sha = hashlib.sha256(conteudo).hexdigest()
        nome = f"pld_horario_{ano}"
        if estado["arquivos"].get(nome, {}).get("sha256") == sha:
            continue
        destino = raiz / "series" / "ccee" / "pld-horario" / f"{ano}.csv"
        destino.parent.mkdir(parents=True, exist_ok=True)
        corpo = io.StringIO()
        escritor = csv.writer(corpo, lineterminator="\n")
        escritor.writerow(COLUNAS)
        escritor.writerows(linhas(conteudo))
        destino.write_text("\n".join(CABECALHO) + "\n" + corpo.getvalue(), encoding="utf-8")
        estado["arquivos"][nome] = {"url": links[ano], "sha256": sha, "coletado_em": local.isoformat(timespec="seconds")}
        mudou.append(ano)
    if mudou:
        ultimo = raiz / "series" / "ccee" / "pld-horario" / f"{max(int(n[-4:]) for n in estado['arquivos'])}.csv"
        fim = ultimo.read_text(encoding="utf-8").rstrip("\n").rsplit("\n", 1)[-1].split(",")[0]
        estado["cobre_ate"] = fim[:10]
        estado["fonte"] = PAGINA
        estado["licenca"] = "CC BY 4.0"
        (raiz / "estado").mkdir(exist_ok=True)
        (raiz / "estado" / "ccee.json").write_text(json.dumps(estado, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"mudou": bool(mudou), "anos": mudou, "cobre_ate": estado.get("cobre_ate")}
