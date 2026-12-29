"""Coletores da ANEEL para o painel de Distribuição (#33, par 2 do site).

Três conjuntos do portal de dados abertos da ANEEL, licenciados sob a Open
Database License (ODbL):

- Indicadores coletivos de continuidade (DEC e FEC): valor mensal apurado por
  conjunto de unidades consumidoras, número de consumidores (NumCon) e limite
  anual de cada conjunto. Publicamos só agregados por estado, ponderados pelo
  número de consumidores; nenhuma distribuidora é listada nem ranqueada.
- IndQual Município: os municípios de cada conjunto de unidades consumidoras, que
  dizem em que estado ele está.
- Relação de empreendimentos de geração distribuída: potência instalada e
  número de empreendimentos por estado e fonte, no mês de referência do arquivo.
  Nada que identifique pessoa, endereço ou empreendimento é publicado.

O robots.txt do portal proíbe /api/ e pede 10 segundos entre requisições: os
links vêm da página pública de cada conjunto, com 10 segundos entre pedidos.
Os arquivos são grandes (cerca de 280 MB juntos) e mudam no máximo uma vez por
mês; o workflow distribuicao.yml roda uma vez por semana.

Os originais vão inteiros, byte a byte, para a release do mês (originais.py). O
portal troca o arquivo de geração distribuída sem guardar o anterior: o original
é o único jeito de refazer o número de um mês passado. A ANEEL oculta o nome e
parte do CPF e do CEP das pessoas físicas; o nome empresarial de parte dos
microempreendedores individuais traz o CPF. O cálculo não lê esses campos.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
import urllib.request
from collections import defaultdict
from datetime import datetime
from math import log
from pathlib import Path
from statistics import median
from typing import Callable, Iterable

from . import originais
from .ccee import AGENTE, INTERVALO
from .esquema import ErroDeEsquema
from .estado import BRASILIA

PORTAL = "https://dadosabertos.aneel.gov.br/dataset/"
CONTINUIDADE = "indicadores-coletivos-de-continuidade-dec-e-fec"
GD = "relacao-de-empreendimentos-de-geracao-distribuida"
MUNICIPIOS = "indqual-municipio"
ARQUIVOS = {
    CONTINUIDADE: ["indicadores-continuidade-coletivos-2020-2029.parquet", "indicadores-continuidade-coletivos-limite.csv"],
    GD: ["empreendimento-geracao-distribuida.parquet"],
    MUNICIPIOS: ["indqual-municipio.csv"],
}
#: As colunas do arquivo de geração distribuída que entram no cálculo. O CNPJ é o
#: da distribuidora.
COLUNAS_GD = ["AnmPeriodoReferencia", "NumCNPJDistribuidora", "SigUF", "SigTipoGeracao", "MdaPotenciaInstaladaKW", "QtdUCRecebeCredito"]
PRIMEIRO_ANO = 2020
#: Parcela dos consumidores dos 12 meses anteriores para um mês final contar como
#: completo, e dos consumidores do estado que precisam ter os dois indicadores e um
#: número de consumidores coerente.
COMPLETO = 0.95
#: O Prodist pede o valor do período com duas casas, as mesmas do limite. Sem arredondar
#: antes da comparação, em ponto flutuante, um valor igual ao limite podia passar dele.
CASAS = 2
#: Os consumidores de um conjunto no mês são tomados como erro da fonte quando ficam mais
#: de FATOR vezes acima, ou mais de FATOR vezes abaixo, da mediana dos meses de cada lado:
#: até VIZINHOS antes e até VIZINHOS depois. O peso do mês passa a ser a mediana dos vizinhos.
#: O fator separa um algarismo a mais ou a menos (dez vezes) da mudança de porte de um
#: conjunto, que na base chega a 3,5 vezes. Está medido em docs/notas/continuidade.md.
FATOR = 5
VIZINHOS = 3

REGIAO = {
    **dict.fromkeys(["AC", "AM", "AP", "PA", "RO", "RR", "TO"], "Norte"),
    **dict.fromkeys(["AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"], "Nordeste"),
    **dict.fromkeys(["DF", "GO", "MS", "MT"], "Centro-Oeste"),
    **dict.fromkeys(["ES", "MG", "RJ", "SP"], "Sudeste"),
    **dict.fromkeys(["PR", "RS", "SC"], "Sul"),
}
#: Distribuidoras sem nenhum empreendimento de GD no arquivo, por sigla do agente.
UF_SEM_GD = {"EBO": "PB", "ENF": "RJ"}
#: As mesmas palavras de qualidade.py, que não pode ser importado daqui.
PARCIAL, SUSPEITO = "parcial", "suspeito"
#: (conjunto, ano, mês).
Mes = tuple[int, int, int]
#: Os dois primeiros algarismos do código de município do IBGE.
UF_DO_IBGE = {
    "11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO", "21": "MA", "22": "PI",
    "23": "CE", "24": "RN", "25": "PB", "26": "PE", "27": "AL", "28": "SE", "29": "BA", "31": "MG", "32": "ES",
    "33": "RJ", "35": "SP", "41": "PR", "42": "SC", "43": "RS", "50": "MS", "51": "MT", "52": "GO", "53": "DF",
}
FONTE = {"UFV": "solar", "EOL": "eolica", "UTE": "termica", "CGH": "hidraulica"}

LICENCA = [
    "# Licença: Open Database License (ODbL) 1.0, conforme o portal de dados abertos da ANEEL; esta base derivada é publicada sob a mesma licença",
    "# Atribuição: Fonte: ANEEL, Dados Abertos (dadosabertos.aneel.gov.br); agregação: Asymptora, asymptora/dados",
    "# Valores sujeitos a revisão pela fonte.",
]
CAB_CONTINUIDADE = [
    "# Asymptora, asymptora/dados: DEC e FEC por estado, apurados e limites, ponderados por consumidores",
    f"# Fonte: ANEEL, Indicadores coletivos de continuidade ({PORTAL}{CONTINUIDADE})",
    *LICENCA,
    "# Método: periodo AAAA-MM: DEC e FEC mensais apurados de cada conjunto, ponderados pelo número de consumidores (NumCon) do conjunto no mês; consumidores, o número publicado.",
    f"# Método: quando o número de consumidores de um conjunto fica mais de {FATOR} vezes acima, ou mais de {FATOR} vezes abaixo, da mediana dos meses de cada lado (até {VIZINHOS} de cada), o peso do mês é a mediana dos vizinhos (no mês em que o conjunto nasce ou acaba, só quando fica acima), e a média de consumidores do período usa o peso.",
    "# Método: nesses meses, o DEC e o FEC do conjunto são os publicados ou os refeitos com o peso (publicado x consumidores publicados / peso), os que estiverem mais perto, em razão, das medianas dos vizinhos.",
    "# Método: periodo AAAA e AAAA-MM/AAAA-MM (12 meses mais recentes): soma de cada mês vezes os consumidores dele, dividida pela média mensal de consumidores (Prodist, Módulo 8, item 204); consumidores, a média mensal; meses, quantos entraram.",
    "# Método: limites anuais da ANEEL ponderados pela média de consumidores dos conjuntos do ano do último mês do período (a ANEEL redesenha os conjuntos a cada ano).",
    "# Método: consumidores_acima_*: consumidores em conjuntos cujo valor do ano civil completo, pela mesma conta (item 202) e com duas casas, passou do limite anual; vazio nos demais períodos.",
    f"# Método: o estado de cada conjunto é o dos municípios dele ({PORTAL}{MUNICIPIOS}). Com municípios em mais de um estado, vale o que tem mais deles; no empate, ou sem município na base, o da distribuidora: o estado com mais empreendimentos de geração distribuída dela (EBO: PB; ENF: RJ).",
    "# Método: meses finais incompletos (algum estado sem dados ou menos de 95% dos consumidores dos 12 meses anteriores) ficam de fora até a ANEEL recebê-los.",
    "# Qualidade: parcial: conjuntos com mais de 5% dos consumidores do estado vieram sem DEC ou sem FEC, e o indicador que falta sai dos demais; suspeito: os consumidores publicados no mês diferem dos pesos em mais de 5% dos consumidores do estado, ou o período tem um mês assim. O valor da fonte não é alterado.",
    "# Unidades: DEC em horas por consumidor; FEC em interrupções por consumidor.",
]
COL_CONTINUIDADE = ["periodo", "uf", "regiao", "meses", "consumidores", "dec_horas", "fec_interrupcoes", "dec_limite_horas", "fec_limite_interrupcoes", "consumidores_acima_dec", "consumidores_acima_fec", "qualidade"]
CAB_GD = [
    "# Asymptora, asymptora/dados: geração distribuída por estado e fonte",
    f"# Fonte: ANEEL, Relação de empreendimentos de geração distribuída ({PORTAL}{GD})",
    *LICENCA,
    "# Método: soma dos empreendimentos ativos no arquivo do mês de referência (periodo), por estado (SigUF) e fonte (SigTipoGeracao: UFV solar, EOL eolica, UTE termica, CGH hidraulica).",
    "# Unidades: potência em kW; ucs_recebem_credito: unidades consumidoras que recebem os créditos.",
]
COL_GD = ["periodo", "uf", "regiao", "fonte", "empreendimentos", "potencia_kw", "ucs_recebem_credito"]


def obter(url: str) -> bytes:
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(pedido, timeout=900) as resposta:
        return resposta.read()


def links(pagina: str) -> dict[str, str]:
    """Nome do arquivo -> link de download, tirados da página pública do conjunto."""
    achados = re.findall(r'href="(https://dadosabertos\.aneel\.gov\.br/dataset/[^"]+/download/([^"/]+))"', pagina)
    return {nome: url for url, nome in achados}


def uf_por_distribuidora(gd: dict[str, list]) -> dict[int, str]:
    """CNPJ da distribuidora -> estado com mais empreendimentos de GD dela."""
    contagem: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for cnpj, uf in zip(gd["NumCNPJDistribuidora"], gd["SigUF"]):
        contagem[cnpj][uf] += 1
    return {cnpj: max(ufs, key=ufs.get) for cnpj, ufs in contagem.items()}


def municipios_por_estado(conteudo: bytes) -> dict[int, dict[str, int]]:
    """Conjunto -> quantos municípios dele há em cada estado, pelo código do IBGE."""
    saida: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in csv.DictReader(io.StringIO(conteudo.decode("latin-1")), delimiter=";"):
        uf = UF_DO_IBGE.get(r["CodMunicipio"][:2])
        if uf is None:
            raise ErroDeEsquema(f"{MUNICIPIOS}: código de município desconhecido, {r['CodMunicipio']}")
        saida[int(r["IdeConjUnidConsumidoras"])][uf] += 1
    return {conjunto: dict(ufs) for conjunto, ufs in saida.items()}


def estado_do_conjunto(municipios: dict[str, int] | None, da_distribuidora: str | None) -> str | None:
    """O estado com mais municípios do conjunto; no empate, ou sem município, o da distribuidora."""
    if not municipios:
        return da_distribuidora
    maior = max(municipios.values())
    primeiros = sorted(uf for uf, n in municipios.items() if n == maior)
    return da_distribuidora if len(primeiros) > 1 and da_distribuidora in primeiros else primeiros[0]


def _num(texto: str) -> float:
    return float(texto.replace(".", "").replace(",", ".")) if "," in texto else float(texto)


def limites(conteudo: bytes) -> dict[tuple[int, int, str], float]:
    """(conjunto, ano, DEC|FEC) -> limite anual."""
    saida = {}
    for r in csv.DictReader(io.StringIO(conteudo.decode("latin-1")), delimiter=";"):
        if r["SigIndicador"] in ("DEC", "FEC"):
            saida[(int(r["IdeConjUndConsumidoras"]), int(r["AnoLimiteQualidade"]), r["SigIndicador"])] = _num(r["VlrLimite"])
    return saida


def meses_trocados(consumidores: dict[Mes, float]) -> dict[Mes, tuple[float, list[Mes]]]:
    """(conjunto, ano, mês) -> peso e meses vizinhos, só onde os consumidores publicados são erro.

    O erro destoa no mesmo sentido dos dois lados. Um conjunto que cresce fica acima dos
    meses de antes e abaixo dos de depois, e não é trocado. No mês em que o conjunto nasce ou
    acaba, dentro da base, um número baixo pode ser real, e só o alto é erro.
    """
    meses: dict[int, list[Mes]] = defaultdict(list)
    for chave in sorted(consumidores):
        meses[chave[0]].append(chave)
    extremos = {f(c[1:] for c in consumidores) for f in (min, max)} if consumidores else set()
    saida = {}
    for chaves in meses.values():
        for i, chave in enumerate(chaves):
            antes, depois = chaves[max(0, i - VIZINHOS) : i], chaves[i + 1 : i + 1 + VIZINHOS]
            medianas = [median(consumidores[c] for c in lado) for lado in (antes, depois) if lado]
            if not medianas:
                continue
            nasce_ou_acaba = len(medianas) == 1 and chave[1:] not in extremos
            n = consumidores[chave]
            if all(n > m * FATOR for m in medianas) or (not nasce_ou_acaba and all(n < m / FATOR for m in medianas)):
                saida[chave] = (median(consumidores[c] for c in antes + depois), antes + depois)
    return saida


def indicador_com_o_mesmo_erro(publicado: dict[str, float], razao: float, vizinhos: dict[str, list[float]]) -> bool:
    """Se o DEC e o FEC do mês foram calculados com os consumidores errados.

    Quando foram, multiplicar os dois por `razao` (consumidores publicados / peso) os traz para
    perto dos meses vizinhos. A distância é a razão, porque o erro multiplica: a diferença
    deixaria perto um valor quase zero. Os dois decidem juntos.
    """
    ganho = 0.0
    for indicador, valor in publicado.items():
        referencia = median(vizinhos[indicador]) if vizinhos.get(indicador) else 0
        if valor > 0 and referencia > 0:
            ganho += abs(log(valor / referencia)) - abs(log(valor * razao / referencia))
    return ganho > 0


def continuidade(ind: dict[str, list], lim: dict[tuple[int, int, str], float], ufs: dict[int, str], siglas: dict[int, str], municipios: dict[int, dict[str, int]] | None = None) -> list[list]:
    """Linhas da série de continuidade por estado (mensal, anual e 12 meses)."""
    # (conjunto, ano, mês) -> {DEC, FEC, NumCon}; conjunto -> estado.
    valores: dict[tuple[int, int, int], dict[str, float]] = defaultdict(dict)
    uf_de: dict[int, str | None] = {}
    for conj, cnpj, ind_, ano, mes, v in zip(ind["IdeConjUndConsumidoras"], ind["NumCNPJ"], ind["SigIndicador"], ind["AnoIndice"], ind["NumPeriodoIndice"], ind["VlrIndiceEnviado"]):
        if ind_ not in ("DEC", "FEC", "NumCon") or ano < PRIMEIRO_ANO or v is None:
            continue
        if conj not in uf_de:
            uf_de[conj] = estado_do_conjunto((municipios or {}).get(conj), ufs.get(cnpj) or UF_SEM_GD.get(siglas.get(cnpj, "").strip()))
        uf = uf_de[conj]
        if not uf:
            continue
        valores[(conj, ano, mes)][ind_] = v
    peso = {k: v["NumCon"] for k, v in valores.items() if "NumCon" in v}
    apurado = {k: {i: v[i] for i in ("DEC", "FEC") if i in v} for k, v in valores.items()}
    trocados = meses_trocados(peso)
    refeitos = {}
    for k, (p, chaves) in trocados.items():
        vizinhos = {i: [apurado[c][i] for c in chaves if i in apurado[c]] for i in apurado[k]}
        if indicador_com_o_mesmo_erro(apurado[k], peso[k] / p, vizinhos):
            refeitos[k] = {i: v * peso[k] / p for i, v in apurado[k].items()}
    apurado |= refeitos
    peso |= {k: p for k, (p, _) in trocados.items()}
    meses = sorted({(a, m) for (_, a, m) in valores})
    # As distribuidoras enviam os meses recentes aos poucos: os meses finais
    # incompletos (menos estados ou menos de 95% dos consumidores dos 12 meses
    # anteriores) ficam de fora até a ANEEL recebê-los.
    total: dict[tuple[int, int], float] = defaultdict(float)
    estados: dict[tuple[int, int], set] = defaultdict(set)
    for (conj, a, m), v in valores.items():
        if "NumCon" in v and "DEC" in v and "FEC" in v:
            total[(a, m)] += peso[(conj, a, m)]
            estados[(a, m)].add(uf_de[conj])
    todos = {uf for uf in uf_de.values() if uf}
    while len(meses) > 12:
        anteriores = [total[am] for am in meses[-13:-1]]
        if estados[meses[-1]] == todos and total[meses[-1]] >= COMPLETO * max(anteriores):
            break
        meses.pop()
    valores = {k: v for k, v in valores.items() if (k[1], k[2]) in set(meses)}
    linhas: list[list] = []

    # Mensal: por estado, ponderado pelos consumidores de cada conjunto no mês. Um
    # conjunto que enviou só um dos dois indicadores entra na conta desse.
    # [peso, DEC x peso, FEC x peso, o peso dos que têm DEC, o dos que têm FEC]
    mensal: dict[tuple[int, int], dict[str, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0] * 5))
    publicado: dict[tuple[str, tuple[int, int]], float] = defaultdict(float)
    desvio: dict[tuple[str, tuple[int, int]], float] = defaultdict(float)
    for (conj, a, m), v in valores.items():
        if "NumCon" in v and ("DEC" in v or "FEC" in v):
            p = peso[(conj, a, m)]
            s = mensal[(a, m)][uf_de[conj]]
            publicado[(uf_de[conj], (a, m))] += v["NumCon"]
            desvio[(uf_de[conj], (a, m))] += abs(p - v["NumCon"])
            s[0] += p
            for i, indicador in ((1, "DEC"), (2, "FEC")):
                if indicador in v:
                    s[i] += apurado[(conj, a, m)][indicador] * p
                    s[i + 2] += p
    marcas = {}
    for am in meses:
        for uf, (n, _, _, nd, nf) in mensal[am].items():
            if desvio[(uf, am)] > (1 - COMPLETO) * n:
                marcas[(uf, am)] = SUSPEITO
            elif min(nd, nf) < COMPLETO * n:
                marcas[(uf, am)] = PARCIAL
    for (ano, mes) in meses:
        for uf, (n, d, f, nd, nf) in sorted(mensal[(ano, mes)].items()):
            if nd > 0 and nf > 0:
                linhas.append([f"{ano}-{mes:02d}", uf, REGIAO[uf], 1, round(publicado[(uf, (ano, mes))]), round(d / nd, 4), round(f / nf, 4), "", "", "", "", marcas.get((uf, (ano, mes)), "completo")])

    # Períodos: cada ano civil e os 12 meses mais recentes. DEC e FEC do período
    # pesam cada mês pelos consumidores dele (Prodist, Módulo 8, REN 956/2021: item 202
    # para o conjunto, 204 para o estado); consumidores, a média mensal dos pesos.
    # A ANEEL redesenha os conjuntos a cada ano: limites e consumidores acima do
    # limite saem dos conjuntos do ano do último mês, e "acima" só em ano civil.
    periodos = [(str(a), [(a, m) for m in range(1, 13) if (a, m) in meses], True) for a in sorted({a for a, _ in meses})]
    if len(meses) >= 12:
        ult = meses[-12:]
        periodos.append((f"{ult[0][0]}-{ult[0][1]:02d}/{ult[-1][0]}-{ult[-1][1]:02d}", ult, False))
    for rotulo, janela, civil in periodos:
        if not janela:
            continue
        ano_limite = janela[-1][0]
        completo = civil and len(janela) == 12
        por_conj: dict[int, dict[str, float]] = defaultdict(lambda: {"DEC": 0.0, "FEC": 0.0, "n": 0.0, "k": 0, "kDEC": 0, "kFEC": 0})
        for (conj, a, m), v in valores.items():
            if a == ano_limite and (a, m) in janela and "NumCon" in v and ("DEC" in v or "FEC" in v):
                c = por_conj[conj]
                for indicador in ("DEC", "FEC"):
                    if indicador in v:
                        c[indicador] += apurado[(conj, a, m)][indicador] * peso[(conj, a, m)]
                        c["k" + indicador] += 1
                c["n"] += peso[(conj, a, m)]
                c["k"] += 1
        lims = defaultdict(lambda: defaultdict(float))
        for conj, c in por_conj.items():
            n = c["n"] / c["k"]
            ld, lf = lim.get((conj, ano_limite, "DEC")), lim.get((conj, ano_limite, "FEC"))
            if ld is None or lf is None:
                continue
            s = lims[uf_de[conj]]
            s["nl"] += n
            s["ld"] += ld * n
            s["lf"] += lf * n
            if completo and c["kDEC"] == 12:
                s["ad"] += n if round(c["DEC"] / n, CASAS) > ld else 0
            if completo and c["kFEC"] == 12:
                s["af"] += n if round(c["FEC"] / n, CASAS) > lf else 0
        for uf in sorted({u for am in janela for u in mensal[am]}):
            partes = [mensal[am][uf] for am in janela if min(mensal[am][uf][3:]) > 0]
            if not partes:
                continue
            n = sum(p[0] for p in partes) / len(partes)
            # O valor do mês é o dos conjuntos que o enviaram, com o peso do estado inteiro.
            dec = sum(p[1] / p[3] * p[0] for p in partes) / n
            fec = sum(p[2] / p[4] * p[0] for p in partes) / n
            do_periodo = {marcas.get((uf, am)) for am in janela}
            s = lims[uf]
            linhas.append([
                rotulo, uf, REGIAO[uf], len(partes), round(n), round(dec, 4), round(fec, 4),
                round(s["ld"] / s["nl"], 4) if s["nl"] else "", round(s["lf"] / s["nl"], 4) if s["nl"] else "",
                round(s["ad"]) if completo else "", round(s["af"]) if completo else "",
                next((x for x in (SUSPEITO, PARCIAL) if x in do_periodo), "completo"),
            ])
    return linhas


def geracao_distribuida(gd: dict[str, list]) -> list[list]:
    soma: dict[tuple[str, str, str], list[float]] = defaultdict(lambda: [0, 0.0, 0])
    for per, uf, tipo, kw, ucs in zip(gd["AnmPeriodoReferencia"], gd["SigUF"], gd["SigTipoGeracao"], gd["MdaPotenciaInstaladaKW"], gd["QtdUCRecebeCredito"]):
        mes, ano = per.split("/")
        s = soma[(f"{ano}-{mes}", uf, FONTE.get(tipo, "outras"))]
        s[0] += 1
        s[1] += kw or 0.0
        s[2] += ucs or 0
    return [[p, uf, REGIAO.get(uf, ""), f, int(e), round(kw, 1), int(u)] for (p, uf, f), (e, kw, u) in sorted(soma.items())]


def _gravar(destino: Path, cabecalho: list[str], colunas: list[str], linhas: Iterable[list]) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    corpo = io.StringIO()
    escritor = csv.writer(corpo, lineterminator="\n")
    escritor.writerow(colunas)
    escritor.writerows(linhas)
    destino.write_text("\n".join(cabecalho) + "\n" + corpo.getvalue(), encoding="utf-8")


def _gravar_estado(caminho: Path, estado: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(estado, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def novo_mes_em(anterior: dict, continuidade_ate: str, agora: str) -> str:
    """Quando o último mês completo de DEC e FEC mudou pela última vez.

    Guarda a data da coleta em que o mês apareceu; sem mudança, mantém a anterior.
    O site usa essa data para dizer, em "O que mudou", que saiu mês novo da ANEEL.
    """
    if anterior.get("continuidade_ate") == continuidade_ate and anterior.get("novo_mes_em"):
        return anterior["novo_mes_em"]
    return agora


def coletar(raiz: Path, agora: datetime, obter: Callable[[str], bytes] = obter, esperar: Callable[[float], None] = time.sleep) -> dict:
    """Baixa os arquivos, agrega e grava as séries; só regrava o que mudou na fonte."""
    import pyarrow.parquet as pq

    caminho_estado = raiz / "estado" / "distribuicao.json"
    estado = json.loads(caminho_estado.read_text(encoding="utf-8")) if caminho_estado.exists() else {"arquivos": {}}
    brutos: dict[str, bytes] = {}
    urls: dict[str, str] = {}
    primeiro = True
    for conjunto, nomes in ARQUIVOS.items():
        if not primeiro:
            esperar(INTERVALO)
        primeiro = False
        achados = links(obter(PORTAL + conjunto).decode("utf-8"))
        for nome in nomes:
            if nome not in achados:
                raise ErroDeEsquema(f"{PORTAL}{conjunto}: o arquivo {nome} não está na página do conjunto")
            esperar(INTERVALO)
            urls[nome] = achados[nome]
            brutos[nome] = obter(achados[nome])
    shas = {nome: hashlib.sha256(b).hexdigest() for nome, b in brutos.items()}
    local = agora.astimezone(BRASILIA).isoformat(timespec="seconds")
    arquivos: dict[str, dict] = {}
    for nome, sha in shas.items():
        antes = estado["arquivos"].get(nome, {})
        arquivos[nome] = dict(antes) if antes.get("sha256") == sha else {"sha256": sha, "coletado_em": local}
        if not arquivos[nome].get("anexo"):
            arquivos[nome] |= {"url": urls[nome], "bytes": len(brutos[nome]), **originais.guardar(raiz, agora, nome, brutos[nome], sha)}
    guardados = [a["anexo"] for n, a in arquivos.items() if a != estado["arquivos"].get(n)]
    if all(estado["arquivos"].get(n, {}).get("sha256") == s for n, s in shas.items()):
        if guardados:
            _gravar_estado(caminho_estado, estado | {"arquivos": arquivos})
        return {"mudou": False, "originais": guardados}

    gd = pq.read_table(io.BytesIO(brutos[ARQUIVOS[GD][0]]), columns=COLUNAS_GD).to_pydict()
    ind = pq.read_table(io.BytesIO(brutos[ARQUIVOS[CONTINUIDADE][0]]), columns=["IdeConjUndConsumidoras", "NumCNPJ", "SigAgente", "SigIndicador", "AnoIndice", "NumPeriodoIndice", "VlrIndiceEnviado"]).to_pydict()
    siglas = dict(zip(ind["NumCNPJ"], ind["SigAgente"]))
    linhas = continuidade(ind, limites(brutos[ARQUIVOS[CONTINUIDADE][1]]), uf_por_distribuidora(gd), siglas, municipios_por_estado(brutos[ARQUIVOS[MUNICIPIOS][0]]))
    por_ano: dict[str, list[list]] = defaultdict(list)
    for linha in linhas:
        por_ano[linha[0][-7:-3] if "/" in linha[0] else linha[0][:4]].append(linha)
    for ano, ls in por_ano.items():
        _gravar(raiz / "series" / "aneel" / "continuidade-uf" / f"{ano}.csv", CAB_CONTINUIDADE, COL_CONTINUIDADE, ls)

    gd_linhas = geracao_distribuida(gd)
    for ano in sorted({l[0][:4] for l in gd_linhas}):
        destino = raiz / "series" / "aneel" / "gd-uf-fonte" / f"{ano}.csv"
        # Um retrato por mês: mantém os meses anteriores do ano e troca o do arquivo.
        novos = {l[0] for l in gd_linhas if l[0].startswith(ano)}
        antigos = []
        if destino.exists():
            antigos = [r for r in csv.reader(l for l in destino.read_text(encoding="utf-8").splitlines() if not l.startswith("#"))][1:]
            antigos = [r for r in antigos if r[0] not in novos]
        _gravar(destino, CAB_GD, COL_GD, sorted(antigos + [l for l in gd_linhas if l[0].startswith(ano)], key=lambda r: (r[0], r[1], r[3])))

    continuidade_ate = max(l[0] for l in linhas if len(l[0]) == 7)
    estado = {
        "arquivos": arquivos,
        "fonte": "ANEEL, dadosabertos.aneel.gov.br",
        "licenca": "ODbL 1.0",
        "continuidade_ate": continuidade_ate,
        "gd_referencia": max(l[0] for l in gd_linhas),
        "novo_mes_em": novo_mes_em(estado, continuidade_ate, local),
    }
    _gravar_estado(caminho_estado, estado)
    return {"mudou": True, "originais": guardados, **{k: estado[k] for k in ("continuidade_ate", "gd_referencia")}}
