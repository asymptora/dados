"""Registro de cada verificação das fontes (estado/verificacao.json).

Toda execução agendada da coleta (13h07 e 21h37 de Brasília, e as novas
tentativas) grava, com ou sem dado novo, o horário da verificação e o
resultado de cada fonte:

- "dado novo": a fonte publicou algo que ainda não estava aqui;
- "fonte sem atualização": a fonte respondeu, sem nada novo;
- "falha": a fonte não respondeu, mandou arquivo fora do esquema ou a coleta
  quebrou.

O site lê este arquivo para a barra de status e o indicador de frescor; o
workflow abre a issue "coleta-atrasada" quando o último dado novo passa de
36 horas ou quando uma janela prevista falha.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from . import estado

DADO_NOVO, SEM_ATUALIZACAO, FALHA = "dado novo", "fonte sem atualização", "falha"
FONTES = ("ONS", "CCEE", "ANEEL")
LIMITE_SEM_DADO_NOVO = timedelta(hours=36)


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
        "horarios": ["13h07", "21h37"],
        "fontes": fontes,
    }


def atrasada(registro: dict, agora: datetime) -> list[str]:
    """Motivos para a issue "coleta-atrasada"; lista vazia quando está tudo normal."""
    motivos = []
    if registro.get("resultado") == FALHA:
        falhas = [n for n, f in registro["fontes"].items() if f.get("resultado") == FALHA and f.get("verificada_em") == registro["verificada_em"]]
        motivos.append(f"a verificação de {registro['verificada_em']} falhou em: {', '.join(falhas)}")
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
