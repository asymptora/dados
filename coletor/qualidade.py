"""Qualidade do que a fonte publicou: a tabela qualidade/AAAA.csv e a coluna
`qualidade` das séries do ONS.

Uma linha por dia, grandeza e motivo. A situação é uma de três:

- ausente: a fonte não publicou a grandeza no dia (ou o arquivo do mês);
- parcial: publicou com horas faltando, com valor tão baixo que parte das
  usinas ficou de fora, ou com uma carga que não fecha com a geração (regra de
  conferencia.py);
- suspeito: publicou um valor que não se espera (as regras de VALORES e as de
  coerencia.py, que comparam o dia com os vizinhos).

O valor da fonte nunca é alterado: a marca acompanha o dado. Quando a fonte
corrige o dia, a linha recebe `resolvido_em` e fica na tabela.

Na série, a coluna diz completo, parcial ou suspeito em cada linha. Um dia
ausente não tem linha, e só aparece na tabela.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

from . import agregacao as ag
from . import coerencia, conferencia, estado, manifesto, saida
from . import fontes as f
from . import series as s
from .baixar import periodo
from .situacao import CONJUNTO_DA_GRANDEZA

AUSENTE, PARCIAL, SUSPEITO, COMPLETO = "ausente", "parcial", "suspeito", "completo"

COLUNAS = ["data", "conjunto", "grandeza", "situacao", "motivo", "valor", "referencia", "detectado_em", "resolvido_em"]
CABECALHO = [
    "# Asymptora, asymptora/dados: dias em que a fonte publicou dado ausente, parcial ou suspeito",
    "# Fonte: conferência das séries de series/ (ONS e CCEE), com a regra de coletor/conferencia.py e coletor/qualidade.py",
    "# Licença: Creative Commons Atribuição 4.0 Internacional (CC BY 4.0), Asymptora",
    "# Atribuição: Asymptora, a partir de dados do ONS e da CCEE. Fontes: ONS, Dados Abertos (dados.ons.org.br); CCEE, Dados Abertos (dadosabertos.ccee.org.br)",
    "# Método: situacao: ausente (sem dado), parcial (faltam horas ou parte das usinas, ou a carga não fecha com a geração) ou suspeito (valor inesperado). O valor da fonte é publicado sem alteração.",
    "# Método: valor e referencia, conforme o motivo: sem dados, a mediana dos dias vizinhos em referencia; faltam horas, as horas com dado e as esperadas; valor baixo, a média do dia e a mediana dos vizinhos; não fecham, a maior diferença numa hora entre a carga e a geração do SIN e o limite, em MWmed; valor vazio na fonte, as linhas vazias da série no dia e o total delas; valor inesperado, o valor mais distante do dia e o limite.",
    "# Método: vizinhos são os dias com dado até sete antes e sete depois. detectado_em é quando esta conferência viu o caso; o histórico anterior a 26/12/2026 foi conferido de uma vez.",
    "# Horário: Brasília (UTC-03:00).",
]

SEM_DADOS, FALTAM_HORAS, VALOR_BAIXO, NAO_FECHAM = "sem dados", "faltam horas", "valor baixo", "não fecham"
_DA_REGRA = {"ausente": (AUSENTE, SEM_DADOS), "horas": (PARCIAL, FALTAM_HORAS), "nivel": (PARCIAL, VALOR_BAIXO), "balanco": (PARCIAL, NAO_FECHAM)}

#: Reservatório acima deste percentual da capacidade é suspeito. O Norte passa
#: de 105% em 1.252 dias (2005 a 2013, 2022 e 2023), até 112,5%, sempre
#: coerente com a razão entre a energia e a capacidade publicadas: é operação,
#: não erro.
MAXIMO_EAR = 115.0
MAXIMO_CMO = 10_000.0
MINUTOS_DO_DIA = 1440


@dataclass(frozen=True)
class Regra:
    """Um valor inesperado: abaixo do mínimo ou acima do máximo."""

    serie: s.Serie
    coluna: str
    grandeza: tuple[str, ...]  # palavra fixa e colunas que completam o nome
    minimo: float | None
    maximo: float | None


VALORES = (
    Regra(s.GERACAO_HORARIA, "geracao_mwmed", ("geracao", "fonte", "subsistema"), 0, None),
    Regra(s.CARGA_HORARIA, "carga_mwmed", ("carga", "subsistema"), 0, None),
    Regra(s.CORTES_HORARIO, "energia_nao_gerada_mwh", ("cortes", "fonte", "subsistema"), 0, None),
    Regra(s.CORTES_HORARIO, "energia_nao_gerada_final_mwh", ("cortes finais", "fonte", "subsistema"), 0, None),
    Regra(s.GERACAO_APURADA_HORARIA, "geracao_verificada_mwh", ("geracao apurada", "fonte", "subsistema"), 0, None),
    Regra(s.CORTES_HORARIO, "energia_nao_gerada_regra_atual_mwh", ("cortes pela regra atual", "fonte", "subsistema"), 0, None),
    Regra(s.CORTES_USINA_DIARIO, "minutos_restricao", ("minutos de corte", "fonte", "subsistema"), None, MINUTOS_DO_DIA),
    Regra(s.ENA_DIARIO, "ena_bruta_mwmed", ("ena", "subsistema"), 0, None),
    Regra(s.ENA_DIARIO, "ena_armazenavel_mwmed", ("ena armazenavel", "subsistema"), 0, None),
    Regra(s.EAR_DIARIO, "ear_percentual", ("ear", "subsistema"), 0, MAXIMO_EAR),
    # CMO negativo existe na fonte (251 horas desde 2020) e não é marcado.
    Regra(s.CMO_HORARIO, "cmo_rs_mwh", ("cmo", "subsistema"), None, MAXIMO_CMO),
)


#: Séries dos dois conjuntos de restrição, com a coluna que pode vir vazia em cada uma.
DOS_CORTES = {
    s.CORTES_HORARIO: "energia_nao_gerada_final_mwh",
    s.CORTES_USINA_DIARIO: "energia_nao_gerada_final_mwh",
    s.GERACAO_APURADA_HORARIA: "geracao_verificada_mwh",
}


@dataclass(frozen=True)
class Marca:
    data: str
    conjunto: str
    grandeza: str
    situacao: str
    motivo: str
    valor: float | None
    referencia: float | None

    @property
    def chave(self) -> tuple[str, str, str]:
        return self.data, self.grandeza, self.motivo


def _da_conferencia(x: conferencia.Suspeita) -> Marca:
    situacao, motivo = _DA_REGRA[x.motivo]
    valor, referencia = x.valor, x.mediana_vizinhos
    if x.motivo == "horas":
        valor, referencia = x.horas, conferencia.HORAS_DO_DIA
    elif x.motivo == "balanco":
        referencia = conferencia.LIMITE_BALANCO
    return Marca(x.dia.isoformat(), CONJUNTO_DA_GRANDEZA[x.grandeza.split()[0]], x.grandeza, situacao, motivo, valor, referencia)


def fora_dos_limites(regra: Regra, linhas: list[dict]) -> list[Marca]:
    """Uma marca por dia e grandeza, com o valor mais distante do limite."""
    piores: dict[tuple[str, str], tuple[float, float, str]] = {}
    for l in linhas:
        valor = l[regra.coluna]
        if valor is None:
            continue
        if regra.minimo is not None and valor < regra.minimo:
            limite, motivo = regra.minimo, "valor negativo" if regra.minimo == 0 else "abaixo do mínimo"
        elif regra.maximo is not None and valor > regra.maximo:
            limite, motivo = regra.maximo, "acima do máximo"
        else:
            continue
        tempo = l[regra.serie.coluna_tempo]
        dia = (tempo.date() if isinstance(tempo, datetime) else tempo).isoformat()
        grandeza = " ".join([regra.grandeza[0], *(l[c] for c in regra.grandeza[1:])])
        antes = piores.get((dia, grandeza))
        if antes is None or abs(valor - limite) > abs(antes[0] - antes[1]):
            piores[dia, grandeza] = (valor, limite, motivo)

    def conjunto(grandeza: str) -> str:
        if regra.serie in DOS_CORTES:
            return f.CORTE_EOLICA.id if " eolica " in grandeza else f.CORTE_SOLAR.id
        return regra.serie.conjuntos[0]

    return [Marca(dia, conjunto(g), g, SUSPEITO, motivo, valor, limite) for (dia, g), (valor, limite, motivo) in piores.items()]


def meses_sem_corte(raiz: Path, ano: int) -> list[Marca]:
    """Meses sem arquivo de cortes na fonte, entre o primeiro e o último coletados."""
    marcas = []
    for conjunto, fonte in ((f.CORTE_EOLICA, "eolica"), (f.CORTE_SOLAR, "solar")):
        meses = {p[0].date() for nome in manifesto.carregar(raiz, conjunto)["arquivos"] if (p := periodo(nome))}
        for mes in range(1, 13):
            primeiro = date(ano, mes, 1)
            if meses and min(meses) < primeiro < max(meses) and primeiro not in meses:
                marcas.append(Marca(primeiro.isoformat(), conjunto.id, f"cortes {fonte}", AUSENTE, "sem o arquivo do mês", None, None))
    return marcas


def cortes_sem_valor(raiz: Path, ano: int) -> list[Marca]:
    """Dias com corte em que a fonte não publicou a energia final ou a geração das usinas.

    valor e referencia: as linhas vazias do dia e o total de linhas.
    """
    marcas = []
    for serie, grandeza in ((s.CORTES_HORARIO, "cortes finais"), (s.GERACAO_APURADA_HORARIA, "geracao apurada")):
        contagem: dict[tuple[str, str], list[int]] = {}
        for l in saida.ler(raiz, serie, ano):
            c = contagem.setdefault((l["instante"].date().isoformat(), f"{grandeza} {l['fonte']} {l['subsistema']}"), [0, 0])
            c[0] += l[DOS_CORTES[serie]] is None
            c[1] += 1
        for (dia, nome), (vazias, total) in contagem.items():
            if vazias:
                conjunto = f.CORTE_EOLICA if " eolica " in nome else f.CORTE_SOLAR
                marcas.append(Marca(dia, conjunto.id, nome, PARCIAL, "a fonte deixou o valor vazio", vazias, total))
    return marcas


def dos_incoerentes(achados: list[coerencia.Incoerente]) -> list[Marca]:
    """Uma marca por dia, grandeza e motivo, com o valor mais distante da referência."""
    piores: dict[tuple[date, str, str], coerencia.Incoerente] = {}
    for x in achados:
        antes = piores.get((x.dia, x.grandeza, x.motivo))
        if antes is None or abs(x.valor - x.referencia) > abs(antes.valor - antes.referencia):
            piores[x.dia, x.grandeza, x.motivo] = x
    return [Marca(x.dia.isoformat(), CONJUNTO_DA_GRANDEZA[x.grandeza.split()[0]], x.grandeza, SUSPEITO, x.motivo, x.valor, x.referencia) for x in piores.values()]


def marcas(raiz: Path, ano: int) -> list[Marca]:
    """Tudo o que se marca num ano, das séries gravadas em raiz."""
    linhas = conferencia.ler_linhas(raiz, (ano - 1, ano, ano + 1))
    achadas = [_da_conferencia(x) for x in conferencia.suspeitas(linhas, date(ano, 1, 1), date(ano, 12, 31))]
    for regra in VALORES:
        achadas += fora_dos_limites(regra, saida.ler(raiz, regra.serie, ano))
    # Um valor fora do limite fixo já está marcado: não ganha a segunda marca.
    ja = {(m.data, m.grandeza) for m in achadas if m.situacao == SUSPEITO}
    do_ano = [x for x in coerencia.incoerentes(linhas.ear, linhas.ena, linhas.geracao) if x.dia.year == ano]
    achadas += [m for m in dos_incoerentes(do_ano) if (m.data, m.grandeza) not in ja]
    return sorted(achadas + meses_sem_corte(raiz, ano) + cortes_sem_valor(raiz, ano), key=lambda m: m.chave)


def _fora(regra: Regra, linha: dict) -> bool:
    valor = linha[regra.coluna]
    return valor is not None and ((regra.minimo is not None and valor < regra.minimo) or (regra.maximo is not None and valor > regra.maximo))


#: Nome com que conferencia.py chama a grandeza de cada série.
_NOME = {s.GERACAO_HORARIA: "geracao", s.CARGA_HORARIA: "carga", s.CMO_HORARIO: "cmo", s.EAR_DIARIO: "ear", s.ENA_DIARIO: "ena", s.INTERCAMBIO_HORARIO: "intercambio"}
_PIOR = {COMPLETO: 0, PARCIAL: 1, SUSPEITO: 2}


def _da_linha(serie: s.Serie, linha: dict, parciais: set[tuple[date, str]], incoerentes: set[tuple[date | datetime, str]] = frozenset()) -> str:
    if any(_fora(regra, linha) for regra in VALORES if regra.serie is serie):
        return SUSPEITO
    if serie in (s.EAR_DIARIO, s.ENA_DIARIO, s.GERACAO_HORARIA):
        fonte = f"{linha['fonte']} " if serie is s.GERACAO_HORARIA else ""
        if (linha[serie.coluna_tempo], f"{_NOME[serie]} {fonte}{linha['subsistema']}") in incoerentes:
            return SUSPEITO
    if serie in DOS_CORTES:
        return PARCIAL if linha[DOS_CORTES[serie]] is None else COMPLETO
    tempo = linha[serie.coluna_tempo]
    dia, nome = tempo.date() if isinstance(tempo, datetime) else tempo, _NOME.get(serie)
    if serie is s.GERACAO_HORARIA:
        grandezas = [f"geracao {linha['fonte']}", f"geracao {linha['fonte']} {linha['subsistema']}"]
    else:
        grandezas = [nome if serie is s.INTERCAMBIO_HORARIO else f"{nome} {linha['subsistema']}"]
    if serie is s.CARGA_HORARIA:  # não se sabe em que submercado está o erro: o dia inteiro é marcado
        grandezas.append(conferencia.CARGA_E_GERACAO)
    return PARCIAL if any((dia, g) in parciais for g in grandezas) else COMPLETO


def _da_carga_liquida(linha: dict, parcelas: dict[tuple[datetime, str], str]) -> str:
    """A pior marca da carga e das parcelas; parcial quando falta uma delas."""
    subs = f.SUBSISTEMAS if linha["subsistema"] == "SIN" else (linha["subsistema"],)
    marcas_ = [parcelas.get((linha["instante"], sub), COMPLETO) for sub in subs]
    if linha["carga_liquida_mwmed"] is None:
        marcas_.append(PARCIAL)
    return max(marcas_, key=_PIOR.__getitem__)


def marcar_series(raiz: Path, anos: Iterable[int]) -> list[Path]:
    """Refaz a coluna qualidade das séries do ONS nos anos pedidos; devolve o que mudou."""
    gravados = []
    for ano in sorted(anos):
        linhas = conferencia.ler_linhas(raiz, (ano - 1, ano, ano + 1))
        achadas = conferencia.suspeitas(linhas, date(ano, 1, 1), date(ano, 12, 31))
        parciais = {(x.dia, x.grandeza) for x in achadas if x.motivo != "ausente"}
        incoerentes = {(x.tempo, x.grandeza) for x in coerencia.incoerentes(linhas.ear, linhas.ena, linhas.geracao)}
        parcelas: dict[tuple[datetime, str], str] = {}
        for serie in s.SERIES:  # a carga e a geração vêm antes da carga líquida
            do_ano = saida.ler(raiz, serie, ano)
            for l in do_ano:
                if serie is s.CARGA_LIQUIDA_HORARIA:
                    l["qualidade"] = _da_carga_liquida(l, parcelas)
                    continue
                l["qualidade"] = marca = _da_linha(serie, l, parciais, incoerentes)
                if marca != COMPLETO and (serie is s.CARGA_HORARIA or (serie is s.GERACAO_HORARIA and l["fonte"] in ag.PARCELAS)):
                    chave = l["instante"], l["subsistema"]
                    parcelas[chave] = max(marca, parcelas.get(chave, COMPLETO), key=_PIOR.__getitem__)
            if do_ano:
                gravados += saida.gravar(raiz, serie, ano, do_ano)
    return gravados


def _texto(valor: float | None) -> str:
    """Até três casas, sem zeros à direita."""
    if valor is None:
        return ""
    return f"{valor:.3f}".rstrip("0").rstrip(".")


def caminho(raiz: Path, ano: int) -> Path:
    return raiz / "qualidade" / f"{ano}.csv"


def ler(raiz: Path, ano: int) -> list[dict]:
    arquivo = caminho(raiz, ano)
    if not arquivo.exists():
        return []
    return list(csv.DictReader(l for l in arquivo.read_text(encoding="utf-8").splitlines() if not l.startswith("#")))


def juntar(gravadas: list[dict], achadas: list[Marca], quando: str) -> list[dict]:
    """A tabela do ano: abre o que é novo, atualiza o que continua e resolve o que sumiu."""
    abertas = {(l["data"], l["grandeza"], l["motivo"]): l for l in gravadas if not l["resolvido_em"]}
    vistas = {m.chave for m in achadas}
    tabela = [l for l in gravadas if l["resolvido_em"]]
    tabela += [l | {"resolvido_em": quando} for chave, l in abertas.items() if chave not in vistas]
    for m in achadas:
        antes = abertas.get(m.chave)
        tabela.append(
            {
                "data": m.data, "conjunto": m.conjunto, "grandeza": m.grandeza, "situacao": m.situacao, "motivo": m.motivo,
                "valor": _texto(m.valor), "referencia": _texto(m.referencia),
                "detectado_em": antes["detectado_em"] if antes else quando, "resolvido_em": "",
            }
        )
    return sorted(tabela, key=lambda l: (l["data"], l["grandeza"], l["motivo"], l["detectado_em"]))


def anos_a_refazer(raiz: Path, agora: datetime, tudo: bool = False) -> set[int]:
    """O ano da véspera e os que a última coleta mudou (.bruto/resumo.json); com `tudo`, todos.

    Um dia novo muda os vizinhos de até sete dias antes: no começo de janeiro, o
    ano anterior também é refeito.
    """
    hoje = agora.astimezone(estado.BRASILIA).date()
    if tudo:
        return {int(p.name) for p in (raiz / "series").glob("*/*/[0-9][0-9][0-9][0-9]") if p.is_dir()}
    resumo = raiz / ".bruto" / "resumo.json"
    mudaram = json.loads(resumo.read_text(encoding="utf-8")).get("anos", []) if resumo.exists() else []
    return {(hoje - timedelta(days=1)).year, (hoje - timedelta(days=10)).year, *mudaram}


def atualizar(raiz: Path, agora: datetime, anos: set[int]) -> list[Path]:
    """Refaz a tabela dos anos pedidos; devolve os arquivos que mudaram."""
    quando = agora.astimezone(estado.BRASILIA).isoformat(timespec="seconds")
    gravados = []
    for ano in sorted(anos):
        tabela = juntar(ler(raiz, ano), marcas(raiz, ano), quando)
        corpo = io.StringIO()
        escritor = csv.DictWriter(corpo, COLUNAS, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(tabela)
        texto = "\n".join(CABECALHO) + "\n" + corpo.getvalue()
        destino = caminho(raiz, ano)
        if (not tabela and not destino.exists()) or (destino.exists() and destino.read_text(encoding="utf-8") == texto):
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
        gravados.append(destino)
    return gravados
