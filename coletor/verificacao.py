"""Registro de cada verificação das fontes (estado/verificacao.json).

Toda execução agendada da coleta (13h07 e 21h37 de Brasília, e as novas
tentativas) grava, com ou sem dado novo, o horário da verificação e o
resultado de cada fonte:

- "dado novo": a fonte publicou algo que ainda não estava aqui;
- "fonte sem atualização": a fonte respondeu, sem nada novo;
- "falha": a fonte não respondeu, mandou arquivo fora do esquema ou a coleta
  quebrou.

O site lê este arquivo para a barra de status e o indicador de frescor. A
issue "coleta-atrasada" abre quando o último dado novo passa de 36 horas, ou
quando o prazo de uma janela (última tentativa agendada mais 1 h) passa com a
janela sem verificação ou com a verificação em falha.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import estado

DADO_NOVO, SEM_ATUALIZACAO, FALHA = "dado novo", "fonte sem atualização", "falha"
FONTES = ("ONS", "CCEE", "ANEEL")
LIMITE_SEM_DADO_NOVO = timedelta(hours=36)

# Prazo de cada janela: a última tentativa agendada (três horas depois da
# primeira: 16h07 e 00h37 de Brasília, 19h07 e 03h37 UTC) mais 1 h de
# tolerância. Antes do prazo, uma falha ou uma janela sem verificação ainda
# pode se resolver numa nova tentativa.
INICIOS = {"13h": (13, 7), "21h30": (21, 37)}
ULTIMA_TENTATIVA = timedelta(hours=3)
TOLERANCIA = timedelta(hours=1)


def inicio(dia: date, janela: str) -> datetime:
    """Primeira tentativa agendada da janela, em Brasília."""
    hora, minuto = INICIOS[janela]
    return datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=estado.BRASILIA)


def prazo(inicio_da_janela: datetime) -> datetime:
    """Última tentativa agendada da janela mais a tolerância."""
    return inicio_da_janela + ULTIMA_TENTATIVA + TOLERANCIA


def janela_vencida(agora: datetime) -> datetime:
    """Início da janela mais recente cujo prazo já passou."""
    hoje = agora.astimezone(estado.BRASILIA).date()
    inicios = [inicio(hoje - timedelta(days=d), j) for d in (0, 1, 2) for j in INICIOS]
    return max(i for i in inicios if prazo(i) <= agora)


def _ler(caminho: Path) -> dict | None:
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def resultado_ons(resumo: dict | None, codigo: str | None) -> str:
    """0 e 10 são coletas feitas; 3, 4 ou um resumo ausente são falha."""
    if not resumo or resumo.get("erro") or codigo not in ("0", "10"):
        return FALHA
    return DADO_NOVO if resumo.get("mudou") else SEM_ATUALIZACAO


def resultado_ccee(resumo: dict | None) -> str:
    if not resumo or resumo.get("erro"):
        return FALHA
    return DADO_NOVO if resumo.get("mudou") else SEM_ATUALIZACAO


def resultado_aneel(resumo: dict | None, distribuicao: dict | None = None) -> str:
    """Na janela, a ANEEL é a verificação do portal; dado novo vem da coleta semanal (distribuicao)."""
    if distribuicao is not None:
        if distribuicao.get("erro"):
            return FALHA
        return DADO_NOVO if distribuicao.get("mudou") else SEM_ATUALIZACAO
    if not resumo or not resumo.get("no_ar"):
        return FALHA
    return SEM_ATUALIZACAO


def geral(resultados: dict[str, str]) -> str:
    """Falha em alguma fonte pesa mais; depois, dado novo em alguma."""
    valores = set(resultados.values())
    if FALHA in valores:
        return FALHA
    return DADO_NOVO if DADO_NOVO in valores else SEM_ATUALIZACAO


def montar(agora: datetime, resultados: dict[str, str], anterior: dict | None, tentativa: int | None) -> dict:
    """Novo registro: o resultado desta verificação e, por fonte, o último dado novo."""
    local = agora.astimezone(estado.BRASILIA).isoformat(timespec="seconds")
    dia, janela = estado.janela(agora)
    fontes_antes = (anterior or {}).get("fontes") or {}
    fontes = {}
    for nome in FONTES:
        antes = fontes_antes.get(nome) or {}
        r = resultados.get(nome)
        if r is None:  # fonte não verificada nesta execução: mantém o registro anterior
            if antes:
                fontes[nome] = antes
            continue
        fontes[nome] = {
            "resultado": r,
            "verificada_em": local,
            "ultimo_dado_novo_em": local if r == DADO_NOVO else antes.get("ultimo_dado_novo_em"),
        }
    ultimos = [f["ultimo_dado_novo_em"] for f in fontes.values() if f.get("ultimo_dado_novo_em")]
    return {
        "verificada_em": local,
        "janela": janela,
        "data": dia.isoformat(),
        "tentativa": tentativa,
        "resultado": geral({n: f["resultado"] for n, f in fontes.items() if n in resultados}),
        "ultimo_dado_novo_em": max(ultimos) if ultimos else None,
        # Próxima tentativa agendada: a barra do site a mostra quando esta verificação falhou.
        "proxima_tentativa_em": proxima_tentativa(agora).isoformat(timespec="seconds"),
        "horarios": ["13h07", "21h37"],
        "fontes": fontes,
    }


def proxima_tentativa(instante: datetime) -> datetime:
    """Próxima tentativa agendada depois do instante, pelos crons das tentativas
    (estado.AGENDAMENTOS), em Brasília: 13h07, 14h07, 15h07, 16h07, 21h37,
    22h37, 23h37 e 0h37."""
    utc = instante.astimezone(timezone.utc)
    candidatos = []
    for cron in estado.AGENDAMENTOS:
        minuto, hora = (int(campo) for campo in cron.split()[:2])
        for dias in (0, 1):
            dia = utc.date() + timedelta(days=dias)
            agendada = datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=timezone.utc)
            if agendada > utc:
                candidatos.append(agendada)
    return min(candidatos).astimezone(estado.BRASILIA)


def atrasada(registro: dict, agora: datetime) -> list[str]:
    """Motivos para a issue "coleta-atrasada"; lista vazia quando está tudo normal.

    Uma janela sem verificação e uma verificação que falhou só contam depois do
    prazo da janela (última tentativa agendada mais 1 h); o último dado novo
    com mais de 36 horas conta a qualquer momento.
    """
    motivos = []
    verificada = datetime.fromisoformat(registro["verificada_em"])
    vencida = janela_vencida(agora)
    if verificada < vencida:
        motivos.append(
            f"nenhuma verificação da janela de {vencida.isoformat()} até o prazo de {prazo(vencida).isoformat()} "
            "(última tentativa agendada mais 1 h)"
        )
    if registro.get("resultado") == FALHA:
        janela = inicio(date.fromisoformat(registro["data"]), registro["janela"])
        if agora >= prazo(janela):
            falhas = [n for n, f in registro["fontes"].items() if f.get("resultado") == FALHA and f.get("verificada_em") == registro["verificada_em"]]
            motivos.append(
                f"a verificação de {registro['verificada_em']} falhou em {', '.join(falhas)}, e o prazo da janela "
                f"({prazo(janela).isoformat()}) passou sem nova verificação"
            )
    ultimo = registro.get("ultimo_dado_novo_em")
    if ultimo is None or agora - datetime.fromisoformat(ultimo) > LIMITE_SEM_DADO_NOVO:
        motivos.append(f"o último dado novo ({ultimo or 'nenhum'}) passou de 36 horas")
    return motivos


def _maior_coletado_em(estado_fonte: dict | None) -> str | None:
    datas = [a.get("coletado_em") for a in ((estado_fonte or {}).get("arquivos") or {}).values() if a.get("coletado_em")]
    return max(datas) if datas else None


def semente(raiz: Path) -> dict:
    """Registro anterior a partir dos estados que já existem, para o primeiro
    registro não dar o último dado novo como ausente."""
    coleta = (estado.carregar(raiz) or {}).get("coleta") or {}
    ultimos = {
        "ONS": coleta.get("concluida_em"),
        "CCEE": _maior_coletado_em(_ler(raiz / "estado" / "ccee.json")),
        "ANEEL": _maior_coletado_em(_ler(raiz / "estado" / "distribuicao.json")),
    }
    return {"fontes": {nome: {"ultimo_dado_novo_em": em} for nome, em in ultimos.items() if em}}


def registrar(raiz: Path, agora: datetime, resultados: dict[str, str], tentativa: int | None) -> dict:
    caminho = raiz / "estado" / "verificacao.json"
    registro = montar(agora, resultados, _ler(caminho) or semente(raiz), tentativa)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(registro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return registro


def resultados_da_janela(raiz: Path, codigo_ons: str | None) -> dict[str, str]:
    """Resultados de ONS, CCEE e ANEEL a partir dos resumos que a execução deixou em .bruto."""
    bruto = raiz / ".bruto"
    return {
        "ONS": resultado_ons(_ler(bruto / "resumo.json"), codigo_ons),
        "CCEE": resultado_ccee(_ler(bruto / "ccee.json")),
        "ANEEL": resultado_aneel(_ler(bruto / "aneel.json")),
    }


# O vigia do agendador: o Worker asymptora-agenda (ADR 0025 do site) dispara
# cada tentativa da coleta. Se nenhuma foi disparada desde o início da última
# janela vencida, o Worker parou (segredo errado, chave revogada, gatilho
# removido). A conta é pela janela, e não por horas corridas: entre a última
# tentativa de uma janela e a primeira da seguinte passam até 12h30, e o
# GitHub pode atrasar em horas a execução deste vigia.
AGENDADOR = "asymptora-agenda[bot]"


def agendador_parado(execucoes: list[dict], agora: datetime) -> str | None:
    """Motivo, se o Worker não disparou nenhuma tentativa da última janela vencida; None se está em dia.

    `execucoes` são os `workflow_runs` da API do GitHub para coleta.yml."""
    disparos = [
        datetime.fromisoformat(execucao["created_at"].replace("Z", "+00:00"))
        for execucao in execucoes
        if execucao.get("event") == "workflow_dispatch"
        and (execucao.get("triggering_actor") or {}).get("login") == AGENDADOR
    ]
    if not disparos:
        return f"nenhuma coleta disparada por {AGENDADOR} nas últimas execuções"
    ultimo = max(disparos)
    janela = janela_vencida(agora)
    if ultimo < janela:
        horas = int((agora - ultimo).total_seconds() // 3600)
        return (
            f"a última coleta disparada por {AGENDADOR} foi em {ultimo.isoformat()}, há {horas} h; "
            f"nenhuma tentativa da janela de {janela.isoformat()} foi disparada"
        )
    return None
