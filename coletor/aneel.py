"""Verificação do portal de dados abertos da ANEEL (#33, par 2 do site).

Os coletores da ANEEL (DEC e FEC, geração distribuída) dependem do portal, que em 20/12/2026 recusava a conexão TLS. Enquanto não houver
coletor, cada janela de coleta pergunta ao catálogo pelos conjuntos que o par
2 usa e guarda o resultado em estado/aneel.json, que só muda quando o portal
cai ou volta: sem commit a cada janela.

Se o portal recusar por 48 horas seguidas, o workflow abre uma issue com o
rótulo "fonte-aneel" e o erro; ela se fecha quando o portal volta a responder.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from .baixar import AGENTE
from .estado import BRASILIA

# O robots.txt do portal proíbe /api/ e pede 10 s entre pedidos: a verificação
# lê a página pública de cada conjunto e conta os links de download.
PAGINA = "https://dadosabertos.aneel.gov.br/dataset/{id}"
INTERVALO = 10.0

#: Conjuntos da ANEEL que o par 2 usa (RFC 0001 do site, Distribuição).
CONJUNTOS = (
    "indicadores-coletivos-de-continuidade-dec-e-fec",
    "relacao-de-empreendimentos-de-geracao-distribuida",
)

#: Tempo de portal fora do ar até a issue automática.
LIMITE = timedelta(hours=48)


def obter(url: str) -> bytes:
    """Uma tentativa por janela: as janelas são as novas tentativas."""
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(pedido, timeout=60) as resposta:
        return resposta.read()


def consultar(conjunto: str, obter: Callable[[str], bytes] = obter) -> dict:
    """Situação de um conjunto no catálogo: ok, ou o erro como texto."""
    try:
        pagina = obter(PAGINA.format(id=conjunto)).decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, ValueError) as erro:
        return {"ok": False, "erro": f"{type(erro).__name__}: {erro}"}
    recursos = len(set(re.findall(r'href="https://dadosabertos\.aneel\.gov\.br/dataset/[^"]+/download/[^"]+"', pagina)))
    if recursos == 0:
        return {"ok": False, "erro": "a página do conjunto respondeu sem nenhum link de download"}
    return {"ok": True, "recursos": recursos}


def carregar(raiz: Path) -> dict | None:
    arquivo = raiz / "estado" / "aneel.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else None


def verificar(raiz: Path, agora: datetime, obter: Callable[[str], bytes] = obter, esperar: Callable[[float], None] | None = time.sleep) -> dict:
    """Consulta o catálogo e atualiza estado/aneel.json quando a situação muda.

    Devolve o resumo da verificação: no_ar, falhando_desde, horas_fora,
    avisar (fora do ar há 48 h ou mais), erro e mudou (o estado foi gravado).
    """
    agora_local = agora.astimezone(BRASILIA).isoformat(timespec="seconds")
    conjuntos = {}
    for i, c in enumerate(CONJUNTOS):
        if i and esperar:
            esperar(INTERVALO)
        conjuntos[c] = consultar(c, obter)
    no_ar = all(v["ok"] for v in conjuntos.values())
    erro = next((f"{c}: {v['erro']}" for c, v in conjuntos.items() if not v["ok"]), None)

    anterior = carregar(raiz) or {}
    falhando_desde = None if no_ar else (anterior.get("falhando_desde") or agora_local)
    estado = {
        "portal": "https://dadosabertos.aneel.gov.br",
        "no_ar": no_ar,
        # Só muda quando o portal cai ou volta; não a cada verificação.
        "desde": agora_local if anterior.get("no_ar") is not no_ar else anterior.get("desde", agora_local),
        "falhando_desde": falhando_desde,
        "erro": erro,
        "conjuntos": conjuntos,
    }
    # Grava só quando o portal cai ou volta (ou na primeira verificação).
    mudou = not anterior or anterior.get("no_ar") is not no_ar
    if mudou:
        arquivo = raiz / "estado" / "aneel.json"
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps(estado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    horas_fora = 0.0
    if falhando_desde:
        horas_fora = (agora - datetime.fromisoformat(falhando_desde)).total_seconds() / 3600
    return {
        "no_ar": no_ar,
        "falhando_desde": falhando_desde,
        "horas_fora": round(horas_fora, 1),
        "avisar": not no_ar and horas_fora >= LIMITE.total_seconds() / 3600,
        "erro": erro,
        "mudou": mudou,
        "conjuntos": conjuntos,
    }
