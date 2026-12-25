"""Linha de comando da coleta.

    python -m coletor coletar                 # rotina: mês corrente e anterior
    python -m coletor coletar --carga-inicial # todo o histórico de cada conjunto
    python -m coletor coletar --somente cmo-semi-horario
    python -m coletor fichas [--conferir]       # fichas de dados de cada série
    python -m coletor aneel                     # verifica o portal da ANEEL (sempre sai com 0)
    python -m coletor ccee [--carga-inicial]    # PLD horário da CCEE (sempre sai com 0)
    python -m coletor distribuicao              # DEC, FEC e GD da ANEEL (semanal)
    python -m coletor verificacao --codigo-ons N # registra a verificação (sempre sai com 0)
    python -m coletor conferencia [--desde AAAA-MM-DD] [--json arquivo]  # dias suspeitos (sempre sai com 0)

Códigos de saída: 0 coleta em dia; 10 coleta feita, mas algum conjunto ainda
não chegou ao dia esperado (a fonte não publicou; nova tentativa em 1 h);
3 arquivo fora do esquema (nada gravado); 4 fonte fora do ar (nada gravado).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from . import aneel, ccee, conferencia, distribuicao, estado, fichas, fontes, verificacao
from .baixar import ErroDeRede
from .coleta import coletar
from .esquema import ErroDeEsquema

EM_DIA, ESQUEMA, REDE, ATRASADO = 0, 3, 4, 10


def _resumo_de_erro(raiz: Path, agora: datetime, tentativa: int | None, tipo: str, mensagem: str) -> None:
    """Resumo para o workflow quando a coleta para: tipo, mensagem e tentativa."""
    dia, janela = estado.janela(agora)
    resumo = {
        "janela": janela,
        "data": dia.isoformat(),
        "tentativa": tentativa,
        "ultima_tentativa": tentativa == estado.TENTATIVAS,
        "rotulo": estado.rotulo(dia, janela, tentativa),
        "mudou": False,
        "erro": {"tipo": tipo, "mensagem": mensagem},
    }
    destino = raiz / ".bruto" / "resumo.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="coletor")
    comandos = parser.add_subparsers(dest="comando", required=True)
    cmd = comandos.add_parser("coletar")
    cmd.add_argument("--raiz", type=Path, default=Path("."))
    cmd.add_argument("--carga-inicial", action="store_true")
    cmd.add_argument("--somente", nargs="*", default=[], metavar="CONJUNTO", help="só estes conjuntos do ONS (ids de coletor/fontes.py)")
    cmd.add_argument("--agora", help="instante ISO 8601, para testes")
    cmd.add_argument(
        "--agendamento",
        default="",
        help="cron da tentativa, enviado pelo Worker asymptora-agenda; vazio numa execução manual",
    )
    fichas_cmd = comandos.add_parser("fichas", help="gera as fichas de dados (README.md de cada série)")
    fichas_cmd.add_argument("--raiz", type=Path, default=Path("."))
    fichas_cmd.add_argument("--conferir", action="store_true", help="só confere; falha se alguma estiver desatualizada")
    aneel_cmd = comandos.add_parser("aneel", help="verifica o portal de dados abertos da ANEEL")
    aneel_cmd.add_argument("--raiz", type=Path, default=Path("."))
    aneel_cmd.add_argument("--agora", help="instante ISO 8601, para testes")
    ccee_cmd = comandos.add_parser("ccee", help="coleta o PLD horário da CCEE")
    ccee_cmd.add_argument("--raiz", type=Path, default=Path("."))
    ccee_cmd.add_argument("--carga-inicial", action="store_true")
    dist_cmd = comandos.add_parser("distribuicao", help="coleta DEC, FEC e geração distribuída da ANEEL")
    dist_cmd.add_argument("--raiz", type=Path, default=Path("."))
    ver_cmd = comandos.add_parser("verificacao", help="registra o resultado de cada fonte nesta verificação")
    ver_cmd.add_argument("--raiz", type=Path, default=Path("."))
    ver_cmd.add_argument("--agora", help="instante ISO 8601, para testes")
    ver_cmd.add_argument("--codigo-ons", default=None, help="código de saída da coleta do ONS")
    ver_cmd.add_argument("--agendamento", default="", help="cron que disparou a coleta")
    ver_cmd.add_argument("--somente-aneel", action="store_true", help="só a ANEEL, a partir da coleta semanal (.bruto/distribuicao.json)")
    conf_cmd = comandos.add_parser("conferencia", help="lista os dias em que uma fonte do ONS veio incompleta (só lê)")
    conf_cmd.add_argument("--raiz", type=Path, default=Path("."))
    conf_cmd.add_argument("--desde", type=date.fromisoformat, default=None, help="primeiro dia conferido, AAAA-MM-DD")
    conf_cmd.add_argument("--json", type=Path, default=None, help="grava o relatório neste arquivo, fora do repositório")
    args = parser.parse_args(argv)

    if args.comando == "conferencia":
        raiz = args.raiz.resolve()
        rel = conferencia.relatorio(raiz, args.desde)
        print(conferencia.texto(rel))
        if args.json:
            destino = args.json.resolve()
            if destino.is_relative_to(raiz):
                print(f"Relatório não gravado: {destino} fica dentro do repositório.", file=sys.stderr)
            else:
                conferencia.gravar_json(rel, destino)
                print(f"Relatório gravado em {destino}")
        # Nunca falha: a conferência é para leitura, não interrompe nada.
        return 0

    if args.comando == "verificacao":
        agora = datetime.fromisoformat(args.agora) if args.agora else datetime.now(timezone.utc)
        raiz = args.raiz.resolve()
        if args.somente_aneel:
            dist = verificacao._ler(raiz / ".bruto" / "distribuicao.json") or {"erro": "sem resumo da coleta semanal"}
            resultados = {"ANEEL": verificacao.resultado_aneel(None, dist)}
        else:
            resultados = verificacao.resultados_da_janela(raiz, args.codigo_ons)
        registro = verificacao.registrar(raiz, agora, resultados, estado.tentativa(args.agendamento) if args.agendamento else None)
        motivos = verificacao.atrasada(registro, agora)
        (raiz / ".bruto").mkdir(exist_ok=True)
        (raiz / ".bruto" / "verificacao.json").write_text(json.dumps({"atrasada": motivos, **registro}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({n: f["resultado"] for n, f in registro["fontes"].items()}, ensure_ascii=False))
        return 0

    if args.comando == "distribuicao":
        raiz = args.raiz.resolve()
        resumo = distribuicao.coletar(raiz, datetime.now(timezone.utc))
        (raiz / ".bruto").mkdir(exist_ok=True)
        (raiz / ".bruto" / "distribuicao.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(resumo, ensure_ascii=False))
        return 0

    if args.comando == "ccee":
        raiz = args.raiz.resolve()
        try:
            resumo = ccee.coletar(raiz, datetime.now(timezone.utc), args.carga_inicial)
        except Exception as erro:  # a CCEE fora do ar não interrompe a coleta do ONS
            resumo = {"mudou": False, "erro": f"{type(erro).__name__}: {erro}"}
        (raiz / ".bruto").mkdir(exist_ok=True)
        (raiz / ".bruto" / "ccee.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(resumo, ensure_ascii=False))
        return 0

    if args.comando == "aneel":
        agora = datetime.fromisoformat(args.agora) if args.agora else datetime.now(timezone.utc)
        raiz = args.raiz.resolve()
        resumo = aneel.verificar(raiz, agora)
        (raiz / ".bruto").mkdir(exist_ok=True)
        (raiz / ".bruto" / "aneel.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if resumo["no_ar"]:
            print("Portal da ANEEL no ar.")
        else:
            print(f"Portal da ANEEL fora do ar há {resumo['horas_fora']} h: {resumo['erro']}")
        # Nunca falha: o portal fora do ar não interrompe a coleta do ONS.
        return 0

    if args.comando == "fichas":
        if args.conferir:
            faltam = fichas.desatualizadas(args.raiz)
            for pasta in faltam:
                print(f"Ficha desatualizada: {pasta}/README.md (rode python -m coletor fichas)", file=sys.stderr)
            return 1 if faltam else 0
        for arquivo in fichas.gerar(args.raiz):
            print(f"Gravada: {arquivo}")
        return 0

    try:
        somente = fontes.conferir_ids(args.somente)
    except ValueError as erro:
        parser.error(str(erro))
    agora = datetime.fromisoformat(args.agora) if args.agora else datetime.now(timezone.utc)
    raiz = args.raiz.resolve()
    tentativa = estado.tentativa(args.agendamento)
    try:
        resultado = coletar(raiz, agora, args.carga_inicial, somente, tentativa=tentativa)
    except ErroDeEsquema as erro:
        _resumo_de_erro(raiz, agora, tentativa, "esquema", str(erro))
        print(f"Arquivo da fonte fora do esquema; nada foi gravado.\n{erro}", file=sys.stderr)
        return ESQUEMA
    except ErroDeRede as erro:
        _resumo_de_erro(raiz, agora, tentativa, "rede", str(erro))
        print(f"Fonte fora do ar; nada foi gravado.\n{erro}", file=sys.stderr)
        return REDE

    print(
        f"{resultado.como_dict()['rotulo'].capitalize()}: "
        f"{len(resultado.gravados)} arquivos gravados, {len(resultado.anexos)} brutos novos."
    )
    if resultado.atrasados:
        print("Ainda sem o dia esperado: " + ", ".join(resultado.atrasados))
        return ATRASADO
    return EM_DIA


if __name__ == "__main__":
    sys.exit(main())
