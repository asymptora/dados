"""Manifesto dos arquivos da fonte, um por conjunto (manifesto/ons/<id>.json).

Para cada arquivo da fonte, o manifesto guarda a URL, o SHA-256, o tamanho, a
data e hora da coleta dessa versão, o dia até o qual ela cobre a série e onde o
bruto está guardado: um anexo Parquet (zstd) da release mensal dados-AAAA-MM.
Uma nova entrada só aparece quando o hash muda, então o histórico do git é o
histórico das versões da fonte.
"""

from __future__ import annotations

import json
from pathlib import Path

from .fontes import LICENCA_ONS, Conjunto


def caminho(raiz: Path, conjunto: Conjunto) -> Path:
    return raiz / "manifesto" / "ons" / f"{conjunto.id}.json"


def carregar(raiz: Path, conjunto: Conjunto) -> dict:
    arquivo = caminho(raiz, conjunto)
    if arquivo.exists():
        return json.loads(arquivo.read_text(encoding="utf-8"))
    return {
        "conjunto": conjunto.id,
        "titulo": conjunto.titulo,
        "pagina": conjunto.pagina,
        "licenca": LICENCA_ONS,
        "arquivos": {},
    }


def salvar(raiz: Path, conjunto: Conjunto, manifesto: dict) -> Path:
    arquivo = caminho(raiz, conjunto)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    manifesto["arquivos"] = dict(sorted(manifesto["arquivos"].items()))
    arquivo.write_text(json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return arquivo


def nome_do_anexo(nome: str, sha256: str) -> str:
    raiz = nome.rsplit(".", 1)[0]
    return f"{raiz}.{sha256[:12]}.parquet"


def cobertura(manifesto: dict) -> str | None:
    """Último dia completo coberto pelas versões atuais dos arquivos (AAAA-MM-DD)."""
    dias = [e["cobre_ate"] for e in manifesto["arquivos"].values() if e.get("cobre_ate")]
    return max(dias) if dias else None
