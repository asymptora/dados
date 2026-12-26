"""Qualidade do que a fonte publicou: a tabela qualidade/AAAA.csv.

Uma linha por dia, grandeza e motivo. A situação é uma de três:

- ausente: a fonte não publicou a grandeza no dia (ou o arquivo do mês);
- parcial: publicou com horas faltando, ou com valor tão baixo que parte das
  usinas ficou de fora (regra de conferencia.py);
- suspeito: publicou um valor que não se espera (as regras de VALORES).

O valor da fonte nunca é alterado: a marca acompanha o dado. Quando a fonte
corrige o dia, a linha recebe `resolvido_em` e fica na tabela.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from . import conferencia, estado, manifesto, saida
from . import fontes as f
from . import series as s
from .baixar import periodo
from .situacao import CONJUNTO_DA_GRANDEZA

AUSENTE, PARCIAL, SUSPEITO = "ausente", "parcial", "suspeito"

COLUNAS = ["data", "conjunto", "grandeza", "situacao", "motivo", "valor", "referencia", "detectado_em", "resolvido_em"]
CABECALHO = [
    "# Asymptora, asymptora/dados: dias em que a fonte publicou dado ausente, parcial ou suspeito",
    "# Fonte: conferência das séries de series/ (ONS e CCEE), com a regra de coletor/conferencia.py e coletor/qualidade.py",
    "# Licença: Creative Commons Atribuição 4.0 Internacional (CC BY 4.0), Asymptora",
    "# Atribuição: Asymptora, a partir de dados do ONS e da CCEE. Fontes: ONS, Dados Abertos (dados.ons.org.br); CCEE, Dados Abertos (dadosabertos.ccee.org.br)",
    "# Método: situacao: ausente (sem dado), parcial (faltam horas ou parte das usinas) ou suspeito (valor inesperado). O valor da fonte é publicado sem alteração.",
    "# Método: valor e referencia, conforme o motivo: sem dados, a mediana dos dias vizinhos em referencia; faltam horas, as horas com dado e as esperadas; valor baixo, a média do dia e a mediana dos vizinhos; valor inesperado, o valor mais distante do dia e o limite.",
    "# Método: vizinhos são os dias com dado até sete antes e sete depois. detectado_em é quando esta conferência viu o caso; o histórico anterior a 26/12/2026 foi conferido de uma vez.",
    "# Horário: Brasília (UTC-03:00).",
]

SEM_DADOS, FALTAM_HORAS, VALOR_BAIXO = "sem dados", "faltam horas", "valor baixo"
_DA_REGRA = {"ausente": (AUSENTE, SEM_DADOS), "horas": (PARCIAL, FALTAM_HORAS), "nivel": (PARCIAL, VALOR_BAIXO)}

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
    Regra(s.CORTES_USINA_DIARIO, "minutos_restricao", ("minutos de corte", "fonte", "subsistema"), None, MINUTOS_DO_DIA),
    Regra(s.ENA_DIARIO, "ena_bruta_mwmed", ("ena", "subsistema"), 0, None),
    Regra(s.ENA_DIARIO, "ena_armazenavel_mwmed", ("ena armazenavel", "subsistema"), 0, None),
    Regra(s.EAR_DIARIO, "ear_percentual", ("ear", "subsistema"), 0, MAXIMO_EAR),
    # CMO negativo existe na fonte (251 horas desde 2020) e não é marcado.
    Regra(s.CMO_HORARIO, "cmo_rs_mwh", ("cmo", "subsistema"), None, MAXIMO_CMO),
)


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
        if regra.serie in (s.CORTES_HORARIO, s.CORTES_USINA_DIARIO):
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


def marcas(raiz: Path, ano: int) -> list[Marca]:
    """Tudo o que se marca num ano, das séries gravadas em raiz."""
    linhas = conferencia.ler_linhas(raiz, (ano - 1, ano, ano + 1))
    achadas = [_da_conferencia(x) for x in conferencia.suspeitas(linhas, date(ano, 1, 1), date(ano, 12, 31))]
    for regra in VALORES:
        achadas += fora_dos_limites(regra, saida.ler(raiz, regra.serie, ano))
    return sorted(achadas + meses_sem_corte(raiz, ano), key=lambda m: m.chave)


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
        return {int(p.stem) for p in (raiz / "series").glob("*/*/[0-9][0-9][0-9][0-9].csv") if p.parts[-3] != "aneel"}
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
