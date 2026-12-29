"""Monta os arquivos das páginas a partir das séries do repositório.

Um painel que falha não derruba os outros: os que deram certo são gravados, e o
comando termina com erro e diz qual falhou.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from indicadores import distribuicao, hidrologia, leitura, operacao, pagina, preco, recentes

BRASILIA = timezone(timedelta(hours=-3))
PAGINAS: dict[str, Callable[[pagina.Contexto], dict]] = {
    "preco": preco.montar,
    "operacao": operacao.montar,
    "hidrologia": hidrologia.montar,
    "distribuicao": distribuicao.montar,
    "recentes": recentes.montar,
}


def commit_atual(raiz: Path) -> str:
    return subprocess.run(["git", "-C", str(raiz), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


def montar(destino: Path, raiz: Path = leitura.RAIZ, dia: date | None = None, commit: str | None = None, agora: datetime | None = None, paginas: dict | None = None) -> list[str]:
    """Grava um arquivo por página em `destino` e devolve as que falharam."""
    momento = (agora or datetime.now(BRASILIA)).astimezone(BRASILIA)
    ctx = pagina.contexto(raiz, commit or commit_atual(raiz), momento.isoformat(timespec="seconds"), dia)
    destino.mkdir(parents=True, exist_ok=True)
    falhas = []
    for nome, funcao in (PAGINAS if paginas is None else paginas).items():
        try:
            conteudo = pagina.texto(funcao(ctx))
        except Exception as erro:  # uma falha não pode derrubar as outras páginas
            falhas.append(nome)
            print(f"{nome}: falhou. {type(erro).__name__}: {erro}", file=sys.stderr)
            continue
        # Troca o arquivo inteiro de uma vez: nunca fica um pela metade.
        parcial = destino / f"{nome}.json.parcial"
        parcial.write_text(conteudo, encoding="utf-8")
        parcial.replace(destino / f"{nome}.json")
        print(f"{nome}: {destino / f'{nome}.json'}")
    if paginas is None:
        print(f"dia: {len(copiar_dias(raiz, destino))} dias fechados")
    return falhas


def copiar_dias(raiz: Path, destino: Path) -> list[Path]:
    """Copia os dias fechados, byte a byte. Eles já estão prontos: nada é calculado de novo."""
    dias = sorted((raiz / "dias").glob("*.json"))
    if dias:
        (destino / "dia").mkdir(exist_ok=True)
    return [Path(shutil.copyfile(p, destino / "dia" / p.name)) for p in dias]
