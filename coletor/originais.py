"""Os originais da CCEE e da ANEEL, guardados como anexos da release mensal.

O original do ONS já vai para a release dados-AAAA-MM (ver coleta.py). Aqui
entram os das outras fontes: cada coletor deixa em .bruto/<release>/ o arquivo
que o workflow envia (.github/scripts/brutos.sh), e registra no seu estado a
release, o anexo e o SHA-256 do arquivo da fonte.
"""

from __future__ import annotations

import gzip
from datetime import datetime
from pathlib import Path

from .estado import BRASILIA


def release(agora: datetime) -> str:
    return f"dados-{agora.astimezone(BRASILIA):%Y-%m}"


def nome_do_anexo(nome: str, sha256: str) -> str:
    """O nome do arquivo com o começo do hash; um CSV vai comprimido (gzip)."""
    raiz, _, extensao = nome.rpartition(".")
    return f"{raiz}.{sha256[:12]}.{extensao}" + (".gz" if extensao == "csv" else "")


def destino(raiz: Path, agora: datetime, anexo: str) -> Path:
    caminho = raiz / ".bruto" / release(agora) / anexo
    caminho.parent.mkdir(parents=True, exist_ok=True)
    return caminho


def guardar(raiz: Path, agora: datetime, nome: str, conteudo: bytes, sha256: str) -> dict:
    """Deixa o original pronto para o envio; devolve a release e o anexo para o estado."""
    anexo = nome_do_anexo(nome, sha256)
    # Sem data no gzip: o mesmo original dá sempre o mesmo anexo.
    destino(raiz, agora, anexo).write_bytes(gzip.compress(conteudo, mtime=0) if anexo.endswith(".gz") else conteudo)
    return {"release": release(agora), "anexo": anexo}
