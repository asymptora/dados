"""Linha de comando da coleta.

    python -m coletor coletar                 # rotina: todo arquivo novo ou trocado na fonte, de qualquer ano
    python -m coletor coletar --carga-inicial # baixa e confere de novo todo o histórico
    python -m coletor coletar --somente cmo-semi-horario
    python -m coletor fichas [--conferir]       # fichas de dados de cada série
    python -m coletor metadados [--conferir]    # metadados/, no padrão aberto da área de energia
    python -m coletor aneel                     # verifica o portal da ANEEL (sempre sai com 0)
    python -m coletor ccee [--carga-inicial]    # PLD horário da CCEE (sempre sai com 0)
    python -m coletor distribuicao              # DEC, FEC e GD da ANEEL (semanal; sempre sai com 0)
    python -m coletor verificacao --codigo-ons N # registra a verificação (sempre sai com 0)
    python -m coletor situacao                  # a situação de cada conjunto, em estado/fontes.json (sempre sai com 0)
    python -m coletor qualidade [--tudo]        # tabela qualidade/AAAA.csv dos anos que a coleta mudou, ou de todos
    python -m coletor parquet [--destino pasta]  # o Parquet anual de cada série do ONS, fora do git
    python -m coletor refazer CONJUNTO... --originais pasta  # as séries de novo, dos originais já guardados
    python -m coletor conferencia [--desde AAAA-MM-DD] [--json arquivo]  # dias suspeitos (sempre sai com 0)

Códigos de saída: 0 coleta em dia; 10 coleta feita, mas algum conjunto ainda
não chegou ao dia esperado (a fonte não publicou; nova tentativa em 1 h);
1 erro do coletor, 3 arquivo fora do esquema e 4 fonte fora do ar em algum
conjunto, que fica como estava; os outros são gravados.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from . import aneel, ccee, conferencia, distribuicao, estado, falhas, fichas, fontes, metadados, parquet, qualidade, refazer, situacao, verificacao
from .coleta import coletar

EM_DIA, INTERNO, ESQUEMA, REDE, ATRASADO = 0, 1, 3, 4, 10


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
    metadados_cmd = comandos.add_parser("metadados", help="gera metadados/, no padrão aberto da área de energia, a partir das fichas e do glossário")
    metadados_cmd.add_argument("--raiz", type=Path, default=Path("."))
    metadados_cmd.add_argument("--conferir", action="store_true", help="só confere; falha se algum estiver desatualizado")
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
    qual_cmd = comandos.add_parser("qualidade", help="refaz a tabela dos dias ausentes, parciais ou suspeitos")
    qual_cmd.add_argument("--raiz", type=Path, default=Path("."))
    qual_cmd.add_argument("--agora", help="instante ISO 8601, para testes")
    qual_cmd.add_argument("--tudo", action="store_true", help="todos os anos das séries, e não só os que a última coleta mudou")
    parq_cmd = comandos.add_parser("parquet", help="gera o Parquet anual de cada série do ONS, fora do git")
    parq_cmd.add_argument("--raiz", type=Path, default=Path("."))
    parq_cmd.add_argument("--destino", type=Path, default=Path(".bruto/series-parquet"))
    ref_cmd = comandos.add_parser("refazer", help="refaz as séries de um conjunto do ONS a partir dos originais guardados")
    ref_cmd.add_argument("conjuntos", nargs="+", metavar="CONJUNTO", help="ids de coletor/fontes.py")
    ref_cmd.add_argument("--raiz", type=Path, default=Path("."))
    ref_cmd.add_argument("--originais", type=Path, required=True, help="pasta com os anexos da release, com o nome que têm nela")
    sit_cmd = comandos.add_parser("situacao", help="registra a situação de cada conjunto e o motivo")
    sit_cmd.add_argument("--raiz", type=Path, default=Path("."))
    sit_cmd.add_argument("--agora", help="instante ISO 8601, para testes")
    sit_cmd.add_argument("--somente-aneel", action="store_true", help="só a ANEEL, depois da coleta semanal")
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

    if args.comando == "qualidade":
        agora = datetime.fromisoformat(args.agora) if args.agora else datetime.now(timezone.utc)
        raiz = args.raiz.resolve()
        for arquivo in qualidade.atualizar(raiz, agora, qualidade.anos_a_refazer(raiz, agora, args.tudo)):
            print(f"Gravada: {arquivo.relative_to(raiz)}")
        return 0

    if args.comando == "refazer":
        raiz = args.raiz.resolve()
        gravados, diferentes = refazer.refazer(raiz, args.originais, fontes.conferir_ids(args.conjuntos))
        print(f"{len(gravados)} arquivos gravados; {len(diferentes)} originais com SHA-256 diferente do manifesto")
        return 0

    if args.comando == "parquet":
        gerados = parquet.gerar(args.raiz.resolve(), args.destino)
        print(f"{len(gerados)} arquivos em {args.destino}, {sum(p.stat().st_size for p in gerados) / 1e6:.1f} MB")
        return 0

    if args.comando == "situacao":
        agora = datetime.fromisoformat(args.agora) if args.agora else datetime.now(timezone.utc)
        registro = situacao.registrar(args.raiz.resolve(), agora, args.somente_aneel)
        for c in registro["conjuntos"]:
            print(f"{c['conjunto']}: {c['situacao']}" + (f" ({c['motivo']})" if c["motivo"] else ""))
        return 0

    if args.comando == "distribuicao":
        raiz = args.raiz.resolve()
        try:
            resumo = distribuicao.coletar(raiz, datetime.now(timezone.utc))
        except Exception as erro:  # o workflow registra a situação antes de falhar
            resumo = {"mudou": False, "erro": falhas.descrever(erro)}
        (raiz / ".bruto").mkdir(exist_ok=True)
        (raiz / ".bruto" / "distribuicao.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(resumo, ensure_ascii=False))
        return 0

    if args.comando == "ccee":
        raiz = args.raiz.resolve()
        try:
            resumo = ccee.coletar(raiz, datetime.now(timezone.utc), args.carga_inicial)
        except Exception as erro:  # a CCEE fora do ar não interrompe a coleta do ONS
            resumo = {"mudou": False, "erro": falhas.descrever(erro)}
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

    if args.comando == "metadados":
        if args.conferir:
            faltam = metadados.desatualizados(args.raiz)
            for arquivo in faltam:
                print(f"Desatualizado: {arquivo} (rode python -m coletor metadados)", file=sys.stderr)
            return 1 if faltam else 0
        for arquivo in metadados.gerar(args.raiz):
            print(f"Gravado: {arquivo}")
        return 0

    try:
        somente = fontes.conferir_ids(args.somente)
    except ValueError as erro:
        parser.error(str(erro))
    agora = datetime.fromisoformat(args.agora) if args.agora else datetime.now(timezone.utc)
    raiz = args.raiz.resolve()
    tentativa = estado.tentativa(args.agendamento)
    resultado = coletar(raiz, agora, args.carga_inicial, somente, tentativa=tentativa)

    print(
        f"{resultado.como_dict()['rotulo'].capitalize()}: "
        f"{len(resultado.gravados)} arquivos gravados, {len(resultado.anexos)} brutos novos."
    )
    for falha in resultado.falhas:
        print(f"{falha['conjunto']} não entrou ({falha['tipo']}): {falha['mensagem']}", file=sys.stderr)
    if resultado.falhas:
        tipos = {falha["tipo"] for falha in resultado.falhas}
        return INTERNO if "interno" in tipos else ESQUEMA if "esquema" in tipos else REDE
    if resultado.atrasados:
        print("Ainda sem o dia esperado: " + ", ".join(resultado.atrasados))
        return ATRASADO
    return EM_DIA


if __name__ == "__main__":
    sys.exit(main())
