"""python -m indicadores montar --destino <pasta>, ou fechar [--reabrir AAAA-MM-DD]"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from indicadores import dia, leitura, montar


def principal(argumentos: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(prog="indicadores")
    comandos = leitor.add_subparsers(dest="comando", required=True)
    m = comandos.add_parser("montar", help="grava o arquivo de cada página, no formato de esquemas/")
    m.add_argument("--destino", type=Path, required=True)
    m.add_argument("--raiz", type=Path, default=leitura.RAIZ, help="clone do asymptora/dados")
    m.add_argument("--dia", type=date.fromisoformat, help="AAAA-MM-DD; sem ele, o último dia completo")
    f = comandos.add_parser("fechar", help="fecha os dias completos e grava as versões devidas em dias/")
    f.add_argument("--raiz", type=Path, default=leitura.RAIZ, help="clone do asymptora/dados")
    f.add_argument("--commit", help="commit de que saem os valores; sem ele, o atual")
    f.add_argument("--montado-depois", action="store_true", help="marca os dias novos como não gravados na época")
    f.add_argument("--reabrir", type=date.fromisoformat, action="append", default=[], metavar="AAAA-MM-DD", help="grava agora a versão seguinte de um dia já fechado; pode se repetir")
    o = leitor.parse_args(argumentos)
    if o.comando == "fechar":
        try:
            gravados = dia.fechar(o.raiz, o.commit or montar.commit_atual(o.raiz), datetime.now(montar.BRASILIA), o.montado_depois, reabrir=o.reabrir)
        except dia.PedidoInvalido as erro:
            print(f"fechar: {erro}", file=sys.stderr)
            return 1
        print("\n".join(str(p.relative_to(o.raiz)) for p in gravados) or "nenhum dia novo nem versão devida")
        return 0
    return 1 if montar.montar(o.destino, o.raiz, o.dia) else 0


if __name__ == "__main__":
    sys.exit(principal())
