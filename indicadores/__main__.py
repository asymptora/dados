"""python -m indicadores montar --destino <pasta>, fechar [--reabrir AAAA-MM-DD], estender --ate AAAA-MM-DD --destino <pasta>, ou cenas"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from indicadores import dia, futuro, leitura, montar


def principal(argumentos: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(prog="indicadores")
    comandos = leitor.add_subparsers(dest="comando", required=True)
    m = comandos.add_parser("montar", help="grava o arquivo de cada página, no formato de esquemas/")
    m.add_argument("--destino", type=Path, required=True)
    m.add_argument("--raiz", type=Path, default=leitura.RAIZ, help="clone do asymptora/dados")
    m.add_argument("--dia", type=date.fromisoformat, help="AAAA-MM-DD; sem ele, o último dia completo")
    m.add_argument("--commit", help="commit de que saem os valores; sem ele, o atual")
    f = comandos.add_parser("fechar", help="fecha os dias completos e grava as versões devidas em dias/")
    f.add_argument("--raiz", type=Path, default=leitura.RAIZ, help="clone do asymptora/dados")
    f.add_argument("--commit", help="commit de que saem os valores; sem ele, o atual")
    f.add_argument("--montado-depois", action="store_true", help="marca os dias novos como não gravados na época")
    f.add_argument("--reabrir", type=date.fromisoformat, action="append", default=[], metavar="AAAA-MM-DD", help="grava agora a versão seguinte de um dia já fechado; pode se repetir")
    e = comandos.add_parser("estender", help="copia as séries e as estende até uma data futura, só para teste")
    e.add_argument("--raiz", type=Path, default=leitura.RAIZ, help="clone do asymptora/dados")
    e.add_argument("--destino", type=Path, required=True, help="pasta nova")
    e.add_argument("--ate", type=date.fromisoformat, required=True, metavar="AAAA-MM-DD")
    e.add_argument("--atrasada", metavar="CONJUNTO", help=f"para {futuro.ATRASO} dias antes")
    e.add_argument("--sem-cmo", type=date.fromisoformat, metavar="AAAA-MM-DD", help="dia sem CMO na fonte")
    c = comandos.add_parser("cenas", help="as datas e as faltas que os testes montam, uma por linha, com as opções de estender")
    c.add_argument("--raiz", type=Path, default=leitura.RAIZ, help="clone do asymptora/dados")
    o = leitor.parse_args(argumentos)
    if o.comando == "cenas":
        for nome, cena in futuro.cenas(futuro.ultimo_dado(o.raiz)).items():
            print("\t".join([nome, *(f"--{k.replace('_', '-')}={v}" for k, v in cena.items())]))
        return 0
    if o.comando == "estender":
        try:
            futuro.estender(o.raiz, o.destino, o.ate, o.atrasada, o.sem_cmo)
        except ValueError as erro:
            print(f"estender: {erro}", file=sys.stderr)
            return 1
        return 0
    if o.comando == "fechar":
        try:
            gravados = dia.fechar(o.raiz, o.commit or montar.commit_atual(o.raiz), datetime.now(montar.BRASILIA), o.montado_depois, reabrir=o.reabrir)
        except dia.PedidoInvalido as erro:
            print(f"fechar: {erro}", file=sys.stderr)
            return 1
        print("\n".join(str(p.relative_to(o.raiz)) for p in gravados) or "nenhum dia novo nem versão devida")
        return 0
    return 1 if montar.montar(o.destino, o.raiz, o.dia, o.commit) else 0


if __name__ == "__main__":
    sys.exit(principal())
