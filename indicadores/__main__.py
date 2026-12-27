"""python -m indicadores montar --destino <pasta>"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from indicadores import leitura, montar


def principal(argumentos: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(prog="indicadores")
    comandos = leitor.add_subparsers(dest="comando", required=True)
    m = comandos.add_parser("montar", help="grava o arquivo de cada página, no formato de esquemas/")
    m.add_argument("--destino", type=Path, required=True)
    m.add_argument("--raiz", type=Path, default=leitura.RAIZ, help="clone do asymptora/dados")
    m.add_argument("--dia", type=date.fromisoformat, help="AAAA-MM-DD; sem ele, o último dia completo")
    o = leitor.parse_args(argumentos)
    return 1 if montar.montar(o.destino, o.raiz, o.dia) else 0


if __name__ == "__main__":
    sys.exit(principal())
