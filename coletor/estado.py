"""Janelas de coleta, cobertura esperada e o estado publicado (estado/coleta.json).

As coletas agendadas rodam às 13h07 e às 21h37 de Brasília (16h07 e 0h37 UTC),
fora da hora cheia, quando o GitHub mais atrasa e descarta agendamentos, com
até três novas tentativas, uma por hora. O estado diz ao site quando foi a
última coleta com dados novos, quando foi a última verificação da fonte e se
cada conjunto está em dia; é gravado ao menos uma vez por janela, mesmo sem
novidade na fonte.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .fontes import DEFASAGEM_ESPERADA

BRASILIA = timezone(timedelta(hours=-3))
AGENDAMENTO_UTC = ("7 16 * * *", "37 0 * * *")
HORARIOS = (("13h", 13, 0), ("21h30", 21, 30))
TENTATIVAS = 4  # a coleta e até três novas tentativas

# Um cron por tentativa, igual aos do workflow de coleta (o teste confere):
# a tentativa vem do cron que disparou, não do relógio, porque o GitHub
# atrasa execuções agendadas e uma execução atrasada não é a tentativa
# seguinte. Execução manual não é tentativa.
AGENDAMENTOS = {
    "7 16 * * *": ("13h", 1),
    "7 17 * * *": ("13h", 2),
    "7 18 * * *": ("13h", 3),
    "7 19 * * *": ("13h", 4),
    "37 0 * * *": ("21h30", 1),
    "37 1 * * *": ("21h30", 2),
    "37 2 * * *": ("21h30", 3),
    "37 3 * * *": ("21h30", 4),
}


def tentativa(agendamento: str | None) -> int | None:
    """Tentativa (1 a 4) do cron que disparou a coleta; None numa execução manual."""
    if not agendamento:
        return None
    if agendamento not in AGENDAMENTOS:
        raise ValueError(f"agendamento desconhecido: {agendamento!r}")
    return AGENDAMENTOS[agendamento][1]


def rotulo(dia: date, janela: str, tentativa: int | None) -> str:
    """"coleta 2026-12-19 13h", com ", tentativa N" nas novas tentativas e ", execução manual" fora do agendamento."""
    base = f"coleta {dia.isoformat()} {janela}"
    if tentativa is None:
        return f"{base}, execução manual"
    return base if tentativa == 1 else f"{base}, tentativa {tentativa}"


def janela(agora: datetime) -> tuple[date, str]:
    """Última janela agendada até agora: (data em Brasília, rótulo da janela)."""
    local = agora.astimezone(BRASILIA)
    candidatos = []
    for dias in (0, 1):
        dia = (local - timedelta(days=dias)).date()
        for rotulo, hora, minuto in HORARIOS:
            inicio = datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=BRASILIA)
            if inicio <= local:
                candidatos.append((inicio, dia, rotulo))
    _, dia, nome = max(candidatos)
    return dia, nome


def esperado(conjunto_id: str, dia: date, rotulo: str) -> date:
    return dia - timedelta(days=DEFASAGEM_ESPERADA[conjunto_id][rotulo])


def ultimo_dia_completo(instantes: list[datetime], passo_minutos: int) -> date | None:
    """Último dia com o último intervalo presente (23h30, 23h ou o próprio dia)."""
    if not instantes:
        return None
    ultimo = max(instantes)
    if passo_minutos >= 1440:
        return ultimo.date()
    fim_do_dia = datetime(ultimo.year, ultimo.month, ultimo.day) + timedelta(days=1) - timedelta(minutes=passo_minutos)
    return ultimo.date() if ultimo >= fim_do_dia else ultimo.date() - timedelta(days=1)


def montar(
    agora: datetime,
    dia: date,
    rotulo: str,
    tentativa: int | None,
    coberturas: dict[str, str | None],
    novidade: bool = True,
    anterior: dict | None = None,
) -> dict:
    """Estado da coleta: `concluida_em` é a última coleta com dados novos (a
    anterior, quando esta não trouxe novidade); `verificada_em`, esta
    verificação da fonte."""
    agora_local = agora.astimezone(BRASILIA).isoformat(timespec="seconds")
    anterior_em = ((anterior or {}).get("coleta") or {}).get("concluida_em")
    conjuntos = {}
    for conjunto_id, cobre_ate in sorted(coberturas.items()):
        meta = esperado(conjunto_id, dia, rotulo).isoformat()
        conjuntos[conjunto_id] = {
            "cobre_ate": cobre_ate,
            "esperado_ate": meta,
            "em_dia": cobre_ate is not None and cobre_ate >= meta,
        }
    return {
        "coleta": {
            "concluida_em": agora_local if novidade or not anterior_em else anterior_em,
            "verificada_em": agora_local,
            "novidade": novidade,
            "janela": rotulo,
            "data": dia.isoformat(),
            "tentativa": tentativa,
        },
        "agendamento_utc": list(AGENDAMENTO_UTC),
        "novas_tentativas": "até 3, uma por hora, enquanto a fonte não publicar",
        # Dias antes da data da coleta que cada conjunto deve cobrir em cada
        # janela; o site usa esta tabela para o indicador de frescor.
        "defasagem_esperada": {c: dict(v) for c, v in sorted(DEFASAGEM_ESPERADA.items())},
        "conjuntos": conjuntos,
    }


def carregar(raiz: Path) -> dict | None:
    arquivo = raiz / "estado" / "coleta.json"
    if not arquivo.exists():
        return None
    return json.loads(arquivo.read_text(encoding="utf-8"))


def nova_janela(anterior: dict | None, dia: date, rotulo: str) -> bool:
    """Verdadeiro na primeira verificação gravada da janela: o estado anterior é de outra janela ou não tem verificação."""
    coleta = (anterior or {}).get("coleta") or {}
    return not coleta.get("verificada_em") or (coleta.get("data"), coleta.get("janela")) != (dia.isoformat(), rotulo)


def salvar(raiz: Path, estado: dict) -> Path:
    arquivo = raiz / "estado" / "coleta.json"
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps(estado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return arquivo
