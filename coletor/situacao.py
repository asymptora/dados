"""A situação de cada conjunto, com o motivo (estado/fontes.json).

estado/verificacao.json diz só "falha" ou "sem atualização" por fonte. Aqui há
uma entrada por conjunto, para o site dizer o que aconteceu e de quem é:

- em_dia: o dia esperado chegou e está completo;
- aguardando: o dia não chegou, e ainda há tentativa prevista na janela;
- nao_publicou: a fonte respondeu, e o dia não está lá depois da última
  tentativa;
- incompleto: o último dia veio com falta de horas ou de parcelas, com valor
  muito baixo ou com a carga longe da geração, pela regra de conferencia.py;
- fora_do_ar: nenhuma tentativa da janela teve resposta;
- falha_nossa: a fonte respondeu e o nosso processo parou, ou recusou o arquivo.

esperado_ate vem do comportamento observado de cada fonte, não de um prazo dela.
A ANEEL publica por mês, sem dia certo: esperado_ate fica vazio, e o conjunto
está em dia quando o portal responde e a última coleta semanal passou.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from . import ccee, conferencia, distribuicao, estado, falhas, manifesto, verificacao
from . import fontes as f

EM_DIA, AGUARDANDO, NAO_PUBLICOU = "em_dia", "aguardando", "nao_publicou"
INCOMPLETO, FORA_DO_AR, FALHA_NOSSA = "incompleto", "fora_do_ar", "falha_nossa"

PLD = "pld_horario"
#: Dias antes da data da coleta que o PLD cobre em cada janela: o do dia
#: seguinte sai à tarde, e a coleta da noite já o encontra. Observado de 20 a
#: 25/12/2026.
DEFASAGEM_PLD = {"13h": 0, "21h30": -1}
#: Dias olhados para trás na conferência do último dia publicado.
DIAS_CONFERIDOS = 30

CONJUNTO_DA_GRANDEZA = {
    "geracao": f.GERACAO.id,
    "carga": f.CARGA.id,
    "cmo": f.CMO.id,
    "pld": PLD,
    "ear": f.EAR.id,
    "ena": f.ENA.id,
    "intercambio": f.INTERCAMBIO.id,
}

#: Os nomes das grandezas em conferencia.py são chaves, sem acento. Estes vão
#: para a tela.
NOME_DA_GRANDEZA = {
    "geracao hidraulica": "geração hidráulica",
    "geracao termica": "geração térmica",
    "geracao nuclear": "geração nuclear",
    "geracao eolica": "geração eólica",
    "geracao solar": "geração solar",
    "geracao mmgd": "geração de MMGD",
    "carga": "carga",
    "cmo": "CMO",
    "ear": "energia armazenada",
    "ena": "energia natural afluente",
    "intercambio": "intercâmbio",
}
NOME_DO_SUBMERCADO = {"SE": "SE/CO", "S": "S", "NE": "NE", "N": "N"}


def motivo_para_a_tela(x: conferencia.Suspeita) -> str:
    """O que falta num dia, em português corrente."""
    if x.motivo == "balanco":
        return f"carga e geração com diferença de até {x.valor / 1000:.1f} GW".replace(".", ",")
    chave, _, resto = x.grandeza.rpartition(" ")
    if resto in NOME_DO_SUBMERCADO:
        nome = f"{NOME_DA_GRANDEZA.get(chave, chave)} {'no' if chave.startswith('geracao') else 'do'} {NOME_DO_SUBMERCADO[resto]}"
    else:
        nome = NOME_DA_GRANDEZA.get(x.grandeza, x.grandeza)
    if x.motivo == "ausente":
        return f"{nome} sem dados"
    if x.motivo == "horas":
        return f"{nome} com {x.horas} de {conferencia.HORAS_DO_DIA} horas"
    return f"{nome} em {100 * x.valor / x.mediana_vizinhos:.0f}% da mediana dos dias vizinhos"


def caminho(raiz: Path) -> Path:
    return raiz / "estado" / "fontes.json"


def _ler(arquivo: Path) -> dict | None:
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else None


def _br(dia: str) -> str:
    return "/".join(reversed(dia.split("-")))


def ha_tentativa(agora: datetime) -> bool:
    """Ainda há tentativa agendada na janela de agora."""
    return estado.janela(verificacao.proxima_tentativa(agora)) == estado.janela(agora)


def decidir(cobre_ate: str | None, esperado_ate: str | None, falha: dict | None, incompleto: str | None, resta: bool, respostas: int) -> tuple[str, str | None]:
    """A situação de um conjunto e o motivo, vazio quando está em dia."""
    if falha and falha["tipo"] != falhas.REDE:
        return FALHA_NOSSA, falha["mensagem"]
    chegou = not falha if esperado_ate is None else cobre_ate is not None and cobre_ate >= esperado_ate
    if chegou:
        return (INCOMPLETO, incompleto) if incompleto else (EM_DIA, None)
    motivo = falha["mensagem"] if falha else f"a fonte respondeu sem o dia {_br(esperado_ate)}"
    if resta:
        return AGUARDANDO, motivo
    return (FORA_DO_AR if respostas == 0 else NAO_PUBLICOU), motivo


def incompletos(raiz: Path, coberturas: dict[str, str | None]) -> dict[str, dict[str, str]]:
    """Conjunto -> dia -> o que falta, nos últimos DIAS_CONFERIDOS dias, pela regra de conferencia.py."""
    dias = [date.fromisoformat(coberturas[c]) for c in CONJUNTO_DA_GRANDEZA.values() if coberturas.get(c)]
    if not dias:
        return {}
    desde = max(dias) - timedelta(days=DIAS_CONFERIDOS)
    # Uma semana a mais para trás: os vizinhos do primeiro dia conferido.
    anos = range((desde - timedelta(days=conferencia.RAIO)).year, max(dias).year + 1)
    achados: dict[str, dict[str, list[str]]] = {}
    for x in conferencia.suspeitas(conferencia.ler_linhas(raiz, anos), desde):
        conjunto, dia = CONJUNTO_DA_GRANDEZA[x.grandeza.split()[0]], x.dia.isoformat()
        if conjunto != PLD and dia <= (coberturas.get(conjunto) or ""):
            achados.setdefault(conjunto, {}).setdefault(dia, []).append(motivo_para_a_tela(x))
    return {c: {d: "; ".join(t) for d, t in por_dia.items()} for c, por_dia in achados.items()}


def _ultimo_completo(cobre_ate: str | None, faltas: dict[str, str]) -> str | None:
    if cobre_ate is None:
        return None
    dia = date.fromisoformat(cobre_ate)
    while dia.isoformat() in faltas:
        dia -= timedelta(days=1)
    return dia.isoformat()


def _ons(raiz: Path, janela: tuple[date, str]) -> list[dict]:
    """O que esta execução viu de cada conjunto do ONS."""
    resumo = _ler(raiz / ".bruto" / "resumo.json")
    falhas_ = {x["conjunto"]: x for x in (resumo or {}).get("falhas", [])}
    quebrou = {"tipo": falhas.INTERNO, "mensagem": "a coleta parou antes de terminar"}
    coberturas = {c.id: manifesto.cobertura(manifesto.carregar(raiz, c)) for c in f.CONJUNTOS}
    faltas = incompletos(raiz, coberturas)
    vistos = []
    for c in f.CONJUNTOS:
        if resumo and c.id not in resumo["conjuntos"]:
            continue  # coleta de só alguns conjuntos
        ate, falta = coberturas[c.id], faltas.get(c.id, {})
        vistos.append(
            {
                "fonte": "ONS",
                "conjunto": c.id,
                "cobre_ate": ate,
                "esperado_ate": estado.esperado(c.id, *janela).isoformat(),
                "ultimo_completo": _ultimo_completo(ate, falta),
                "falha": falhas_.get(c.id) if resumo else quebrou,
                "incompleto": falta.get(ate),
            }
        )
    return vistos


def _ccee(raiz: Path, janela: tuple[date, str]) -> list[dict]:
    resumo = _ler(raiz / ".bruto" / "ccee.json") or {"erro": {"tipo": falhas.INTERNO, "mensagem": "a coleta da CCEE não terminou"}}
    ate = ccee.carregar(raiz).get("cobre_ate")
    dia, nome = janela
    # O coletor recusa um dia sem as 24 horas: todo dia gravado está completo.
    return [
        {
            "fonte": "CCEE",
            "conjunto": PLD,
            "cobre_ate": ate,
            "esperado_ate": (dia - timedelta(days=DEFASAGEM_PLD[nome])).isoformat(),
            "ultimo_completo": ate,
            "falha": resumo.get("erro"),
            "incompleto": None,
        }
    ]


def _aneel(raiz: Path, falha_de) -> list[dict]:
    gravado = _ler(raiz / "estado" / "distribuicao.json") or {}
    coberturas = {distribuicao.CONTINUIDADE: gravado.get("continuidade_ate"), distribuicao.GD: gravado.get("gd_referencia")}
    return [
        {"fonte": "ANEEL", "conjunto": c, "cobre_ate": ate, "esperado_ate": None, "ultimo_completo": ate, "falha": falha_de(c), "incompleto": None}
        for c, ate in coberturas.items()
    ]


def _falha_do_portal(raiz: Path, anteriores: dict[str, dict]):
    """Na janela, a ANEEL é só a verificação do portal: ela não desfaz uma falha
    da coleta semanal, que só a próxima coleta semanal pode desfazer."""
    portal = (_ler(raiz / ".bruto" / "aneel.json") or {}).get("conjuntos", {})

    def falha(conjunto: str) -> dict | None:
        antes = anteriores.get(conjunto) or {}
        if antes.get("situacao") == FALHA_NOSSA:
            return {"tipo": falhas.INTERNO, "mensagem": antes["motivo"]}
        visto = portal.get(conjunto) or {"ok": False, "erro": "o portal não foi verificado"}
        return None if visto["ok"] else {"tipo": falhas.REDE, "mensagem": visto["erro"]}

    return falha


def registrar(raiz: Path, agora: datetime, somente_aneel: bool = False) -> dict:
    """Atualiza estado/fontes.json com o que esta execução viu em .bruto/."""
    janela = estado.janela(agora)
    anteriores = {e["conjunto"]: e for e in (_ler(caminho(raiz)) or {}).get("conjuntos", [])}
    if somente_aneel:
        semanal = _ler(raiz / ".bruto" / "distribuicao.json") or {"erro": {"tipo": falhas.INTERNO, "mensagem": "a coleta semanal não terminou"}}
        vistos = _aneel(raiz, lambda c: semanal.get("erro"))
    else:
        vistos = _ons(raiz, janela) + _ccee(raiz, janela) + _aneel(raiz, _falha_do_portal(raiz, anteriores))

    local = agora.astimezone(estado.BRASILIA).isoformat(timespec="seconds")
    resta = ha_tentativa(agora)
    for v in vistos:
        falha, incompleto = v.pop("falha"), v.pop("incompleto")
        antes = anteriores.get(v["conjunto"], {})
        if antes and estado.janela(datetime.fromisoformat(antes["verificado_em"])) != janela:
            antes = {}  # as tentativas contam por janela
        tentativas = antes.get("tentativas", 0) + 1
        respostas = antes.get("respostas", 0) + (0 if falha and falha["tipo"] == falhas.REDE else 1)
        situacao, motivo = decidir(v["cobre_ate"], v["esperado_ate"], falha, incompleto, resta, respostas)
        anteriores[v["conjunto"]] = {
            "fonte": v["fonte"],
            "conjunto": v["conjunto"],
            "situacao": situacao,
            "motivo": motivo,
            "esperado_ate": v["esperado_ate"],
            "cobre_ate": v["cobre_ate"],
            "ultimo_completo": v["ultimo_completo"],
            "verificado_em": local,
            "tentativas": tentativas,
            "tentativas_em": [*antes.get("tentativas_em", []), local],
            "respostas": respostas,
        }
    proxima = verificacao.proxima_tentativa(agora).isoformat(timespec="seconds")
    ordem = [c.id for c in f.CONJUNTOS] + [PLD, distribuicao.CONTINUIDADE, distribuicao.GD]
    registro = {
        "verificado_em": local,
        "janela": janela[1],
        "data": janela[0].isoformat(),
        "conjuntos": [anteriores[c] | {"proxima_tentativa": proxima} for c in ordem if c in anteriores],
    }
    caminho(raiz).parent.mkdir(parents=True, exist_ok=True)
    caminho(raiz).write_text(json.dumps(registro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return registro
