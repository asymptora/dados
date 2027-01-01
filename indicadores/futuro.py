"""Estende as séries até uma data futura, para montar as páginas antes do dia.

Os textos e os gráficos mudam com o calendário: a virada do ano, o fim do mês, um
29/02. Um erro destes só aparecia no dia. Aqui, cada dia que falta repete as linhas de
sete dias antes, no mesmo dia da semana, e o estado das fontes acompanha.

Não é previsão, e nada daqui é publicado: os valores são inventados para o teste. O
repositório não muda. O resultado é uma cópia das pastas que a montagem lê.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import date, timedelta
from pathlib import Path

#: O que a montagem das páginas lê, no cálculo e no site.
PASTAS = ("dias", "esquemas", "estado", "manifesto", "qualidade", "referencias", "revisoes", "series", "deposito/versoes.json", "conferencia.json")
FONTES = ("ONS", "CCEE")
CMO, PLD = "cmo-semi-horario", "pld_horario"
#: As séries de cada conjunto que pode atrasar. Os de corte ficam de fora: as séries juntam os dois.
SERIES = {
    CMO: ("ons/cmo-horario",),
    PLD: ("ccee/pld-horario",),
    "curva-carga": ("ons/carga-horaria", "ons/carga-liquida-horaria"),
    "geracao-usina-2": ("ons/geracao-horaria", "ons/carga-liquida-horaria"),
    "ear-diario-por-subsistema": ("ons/ear-diario",),
    "ena-diario-por-subsistema": ("ons/ena-diario",),
    "intercambio-nacional": ("ons/intercambio-horario",),
}
#: Dias que uma fonte atrasada deixa de trazer.
ATRASO = 3
#: O dia repetido vem de uma, duas ou três semanas antes: a primeira em que a fonte tem dado.
SEMANAS = (7, 14, 21)
#: Limite do PLD de um ano sem ato: diferente do anterior, para a troca do piso aparecer no teste.
REAJUSTE = 1.1

_DIA = re.compile(r"\d{4}-\d{2}-\d{2}")


def _ler(arquivo: Path) -> tuple[list[str], list[str]]:
    """As linhas de comentário com o cabeçalho, e as de dados."""
    linhas = arquivo.read_text(encoding="utf-8").splitlines()
    corte = next(i for i, l in enumerate(linhas) if not l.startswith("#")) + 1
    return linhas[:corte], linhas[corte:]


def _gravar(arquivo: Path, linhas: list[str]) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def _mensais(pasta: Path) -> list[Path]:
    """Os arquivos por mês de uma série diária ou horária; vazio nas outras."""
    arquivos = sorted(pasta.glob("[0-9]*/*-*.csv"))
    return arquivos if arquivos and _ler(arquivos[-1])[0][-1].split(",")[0] in ("instante", "data") else []


def _series(raiz: Path) -> dict[str, list[Path]]:
    todas = {str(p.relative_to(raiz / "series")): _mensais(p) for p in sorted((raiz / "series").glob("*/*")) if p.is_dir()}
    return {nome: arquivos for nome, arquivos in todas.items() if arquivos}


def ultimo_dado(raiz: Path) -> date:
    """O último dia que todas as séries diárias e horárias têm."""
    return min(date.fromisoformat(max(l[:10] for l in _ler(a[-1])[1])) for a in _series(raiz).values())


def cenas(depois_de: date) -> dict[str, dict]:
    """As datas que costumam quebrar um texto, na próxima vez de cada uma, e duas faltas da fonte."""

    def proxima(mes: int, dia: int) -> date:
        ano = depois_de.year
        while True:
            try:
                if (d := date(ano, mes, dia)) > depois_de:
                    return d
            except ValueError:  # 29/02 em ano sem esse dia
                pass
            ano += 1

    datas = {f"{d:02d}/{m:02d}": {"ate": proxima(m, d)} for m, d in ((1, 1), (1, 10), (1, 31), (2, 28), (2, 29), (3, 1), (12, 31))}
    dez = datas["10/01"]["ate"]
    return datas | {
        "10/01, geração atrasada": {"ate": dez, "atrasada": "geracao-usina-2"},
        "10/01, um dia sem CMO": {"ate": dez, "sem_cmo": dez - timedelta(days=5)},
    }


def _limites(raiz: Path, ate: date) -> dict[int, str]:
    """Completa referencias/limites-pld.csv até o ano da data e devolve o piso de cada ano."""
    arquivo = raiz / "referencias" / "limites-pld.csv"
    topo, linhas = _ler(arquivo)
    while int(linhas[-1][:4]) < ate.year:
        ano, piso, estrutural, horario, resto = linhas[-1].split(",", 4)
        linhas.append(",".join([str(int(ano) + 1), *(f"{REAJUSTE * float(v):.2f}" for v in (piso, estrutural, horario)), resto]))
    _gravar(arquivo, topo + linhas)
    return {int(l[:4]): l.split(",")[1] for l in linhas}


def _repetir(linha: str, dia: date, com_qualidade: bool, pisos: dict[int, str] | None) -> str:
    """A linha de outro dia, na data nova. A marca de qualidade é do dia da fonte, e não passa."""
    ano = int(linha[:4])
    campos = (str(dia) + linha[10:]).split(",")
    if com_qualidade:
        campos[-1] = "completo"
    if pisos and ano in pisos and float(campos[2]) == float(pisos[ano]):
        campos[2] = pisos[dia.year]
    return ",".join(campos)


def _estender_serie(arquivos: list[Path], ate: date, pisos: dict[int, str] | None, sem: date | None) -> None:
    topo = _ler(arquivos[-1])[0]
    com_qualidade = topo[-1].endswith(",qualidade")
    por_dia: dict[str, list[str]] = {}
    for a in arquivos[-2:]:
        for l in _ler(a)[1]:
            por_dia.setdefault(l[:10], []).append(l)
    dia = date.fromisoformat(max(por_dia))
    novas: dict[str, list[str]] = {}
    while (dia := dia + timedelta(days=1)) <= ate:
        modelo = next((por_dia[d] for n in SEMANAS if (d := str(dia - timedelta(days=n))) in por_dia), [])
        if linhas := [_repetir(l, dia, com_qualidade, pisos) for l in modelo]:
            por_dia[str(dia)] = linhas
            if dia != sem:
                novas.setdefault(str(dia)[:7], []).extend(linhas)
    pasta = arquivos[-1].parent.parent
    for mes, linhas in novas.items():
        arquivo = pasta / mes[:4] / f"{mes}.csv"
        _gravar(arquivo, arquivo.read_text(encoding="utf-8").splitlines() + linhas if arquivo.exists() else topo + linhas)


def _marcar_sem_cmo(raiz: Path, dia: date) -> None:
    arquivo = raiz / "qualidade" / f"{dia.year}.csv"
    topo, linhas = _ler(arquivo if arquivo.exists() else max((raiz / "qualidade").glob("[0-9]*.csv")))
    novas = [f"{dia},{CMO},cmo {s},ausente,sem dados,,1,{dia}T13:07:00-03:00," for s in ("N", "NE", "S", "SE")]
    _gravar(arquivo, topo + sorted((linhas if arquivo.exists() else []) + novas))


def _estado(raiz: Path, ate: date, atrasada: str | None) -> None:
    def cobre(nome: str) -> str:
        return str(ate - timedelta(days=ATRASO) if nome == atrasada else ate)

    arquivo = raiz / "estado" / "fontes.json"
    fontes = json.loads(arquivo.read_text(encoding="utf-8"))
    for c in fontes["conjuntos"]:
        if c["fonte"] not in FONTES:
            continue
        nome = c["conjunto"]
        c |= {"situacao": "em_dia", "motivo": None, "esperado_ate": str(ate), "cobre_ate": cobre(nome), "ultimo_completo": cobre(nome)}
        if nome == atrasada:
            c |= {"situacao": "nao_publicou", "motivo": f"a fonte respondeu sem o dia {ate:%d/%m/%Y}"}
    _gravar(arquivo, [json.dumps(fontes, ensure_ascii=False, indent=2)])
    arquivo = raiz / "estado" / "coleta.json"
    coleta = json.loads(arquivo.read_text(encoding="utf-8"))
    for nome, c in coleta["conjuntos"].items():
        c |= {"cobre_ate": cobre(nome), "esperado_ate": str(ate), "em_dia": nome != atrasada}
    _gravar(arquivo, [json.dumps(coleta, ensure_ascii=False, indent=2)])


def estender(raiz: Path, destino: Path, ate: date, atrasada: str | None = None, sem_cmo: date | None = None) -> None:
    """Grava em `destino` as pastas da montagem, com as séries estendidas até `ate`."""
    if atrasada and atrasada not in SERIES:
        raise ValueError(f"conjunto desconhecido: {atrasada}. Os que podem atrasar: {', '.join(SERIES)}")
    if destino.exists():
        raise ValueError(f"{destino} já existe")
    if ate <= (ultimo := ultimo_dado(raiz)):
        raise ValueError(f"a data precisa ser depois do último dado, {ultimo:%d/%m/%Y}")
    for nome in PASTAS:
        if (origem := raiz / nome).is_dir():
            shutil.copytree(origem, destino / nome, ignore=shutil.ignore_patterns("*.parquet"))
        elif origem.exists():
            (destino / nome).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origem, destino / nome)
    pisos = _limites(destino, ate)
    for nome, arquivos in _series(destino).items():
        fim = ate - timedelta(days=ATRASO) if atrasada and nome in SERIES[atrasada] else ate
        _estender_serie(arquivos, fim, pisos if nome in SERIES[PLD] else None, sem_cmo if nome in SERIES[CMO] else None)
    if sem_cmo:
        _marcar_sem_cmo(destino, sem_cmo)
    _estado(destino, ate, atrasada)
