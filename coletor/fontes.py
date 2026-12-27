"""Conjuntos de dados do ONS coletados pela Asymptora e o esquema de cada um.

Todo arquivo da fonte é conferido contra o seu esquema antes de qualquer
gravação. Uma coluna ausente, de tipo inesperado, um valor que não se lê ou um
código fora da lista interrompem a coleta (ver esquema.py).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

LICENCA_ONS = "Creative Commons Atribuição (CC BY), conforme os termos do portal de dados abertos do ONS"
ATRIBUICAO_ONS = "Fonte: ONS, Dados Abertos (dados.ons.org.br)"
NOTA_REVISAO = (
    "Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por "
    "consistência recorrente e podem ser atualizados após a publicação."
)

SUBSISTEMAS = ("SE", "S", "NE", "N")

# Tipos lógicos de coluna. Uma coluna passa quando o tipo Arrow é aceito para
# o tipo lógico e todos os valores se leem (ver esquema.py).
INSTANTE = "instante"
DATA = "data"
NUMERO = "numero"
INTEIRO = "inteiro"
TEXTO = "texto"


@dataclass(frozen=True)
class Conjunto:
    """Um conjunto do portal de dados abertos do ONS (id no CKAN) e o seu esquema."""

    id: str
    # Pasta dos arquivos no bucket público do ONS (dataset/<pasta>/).
    pasta: str
    titulo: str
    # Primeiro dia da carga inicial. Os arquivos da fonte são anuais ou
    # mensais; alguns conjuntos passam de anuais a mensais, e os dois servem.
    inicio: date
    colunas: dict[str, str]
    # Colunas cujos valores, sem espaços nas pontas, pertencem a uma lista fechada.
    codigos: dict[str, frozenset[str]] = field(default_factory=dict)
    # Colunas que, juntas, identificam uma linha: a mesma combinação duas vezes
    # no arquivo é erro, porque contaria em dobro.
    chave: tuple[str, ...] = ()
    # Coluna que data cada linha, usada para a cobertura da fonte.
    coluna_tempo: str = "din_instante"
    # Intervalo entre linhas, em minutos (1440 para dados diários).
    passo_minutos: int = 60
    # Colunas que a fonte só passou a publicar numa data: podem faltar, e
    # ficam vazias, apenas em arquivos que começam antes dela. Num arquivo
    # mais novo, a falta continua sendo erro de esquema.
    opcionais_ate: dict[str, date] = field(default_factory=dict)

    @property
    def pagina(self) -> str:
        return f"https://dados.ons.org.br/dataset/{self.id}"


_SUB = frozenset(SUBSISTEMAS)

CMO = Conjunto(
    id="cmo-semi-horario",
    pasta="cmo_tm",
    titulo="CMO semi-horário por subsistema",
    inicio=date(2020, 1, 1),
    colunas={
        "id_subsistema": TEXTO,
        "din_instante": INSTANTE,
        "val_cmo": NUMERO,
    },
    codigos={"id_subsistema": _SUB},
    passo_minutos=30,
    chave=("din_instante", "id_subsistema"),
)

CARGA = Conjunto(
    id="curva-carga",
    pasta="curva-carga-ho",
    titulo="Curva de carga horária por subsistema",
    inicio=date(2020, 1, 1),
    colunas={
        "id_subsistema": TEXTO,
        "din_instante": INSTANTE,
        "val_cargaenergiahomwmed": NUMERO,
    },
    codigos={"id_subsistema": _SUB},
    chave=("din_instante", "id_subsistema"),
)

GERACAO = Conjunto(
    id="geracao-usina-2",
    pasta="geracao_usina_2_ho",
    titulo="Geração horária por usina",
    inicio=date(2023, 4, 1),
    colunas={
        "din_instante": INSTANTE,
        "id_subsistema": TEXTO,
        "id_estado": TEXTO,
        "cod_modalidadeoperacao": TEXTO,
        "nom_tipousina": TEXTO,
        "nom_usina": TEXTO,
        "id_ons": TEXTO,
        "val_geracao": NUMERO,
    },
    codigos={
        "id_subsistema": _SUB,
        "nom_tipousina": frozenset(
            {"HIDROELÉTRICA", "TÉRMICA", "EOLIELÉTRICA", "FOTOVOLTAICA", "NUCLEAR"}
        ),
    },
    chave=("din_instante", "id_ons", "nom_usina"),
)

# Restrições por constrained-off, uma linha por usina (ou conjunto de usinas)
# e meia hora, para usinas das modalidades Tipo I, Tipo II-B e Tipo II-C.
_COLUNAS_CORTE = {
    "id_subsistema": TEXTO,
    "id_estado": TEXTO,
    "nom_usina": TEXTO,
    "id_ons": TEXTO,
    "ceg": TEXTO,
    "din_instante": INSTANTE,
    "cod_razaorestricao": TEXTO,
    "cod_origemrestricao": TEXTO,
    "val_geracao": NUMERO,
    "val_geracaolimitada": NUMERO,
    "val_disponibilidade": NUMERO,
    "val_geracaoreferencia": NUMERO,
    "val_geracaonaorealizadaapurada": NUMERO,
    "val_geracaonaorealizadaapuradafinal": NUMERO,
    "num_minutos_restricao": INTEIRO,
}
_CODIGOS_CORTE = {
    "id_subsistema": _SUB,
    # REL: indisponibilidade externa (elétrica); CNF: confiabilidade;
    # ENE: razão energética; PAR: parecer de acesso. Vazio: sem restrição.
    "cod_razaorestricao": frozenset({"", "REL", "CNF", "ENE", "PAR"}),
    "cod_origemrestricao": frozenset({"", "LOC", "SIS"}),
}

CORTE_EOLICA = Conjunto(
    id="restricao_coff_eolica_usi",
    pasta="restricao_coff_eolica_tm",
    titulo="Restrição de operação por constrained-off de usinas eólicas",
    inicio=date(2021, 10, 1),
    colunas=_COLUNAS_CORTE,
    codigos=_CODIGOS_CORTE,
    passo_minutos=30,
    chave=("din_instante", "id_ons", "nom_usina"),
)

CORTE_SOLAR = Conjunto(
    id="restricao_coff_fotovoltaica",
    pasta="restricao_coff_fotovoltaica_tm",
    titulo="Restrição de operação por constrained-off de usinas fotovoltaicas",
    inicio=date(2024, 4, 1),
    colunas=_COLUNAS_CORTE,
    codigos=_CODIGOS_CORTE,
    passo_minutos=30,
    chave=("din_instante", "id_ons", "nom_usina"),
)

EAR = Conjunto(
    id="ear-diario-por-subsistema",
    pasta="ear_subsistema_di",
    titulo="Energia armazenada (EAR) diária por subsistema",
    inicio=date(2000, 1, 1),
    colunas={
        "id_subsistema": TEXTO,
        "ear_data": DATA,
        "ear_max_subsistema": NUMERO,
        "ear_verif_subsistema_mwmes": NUMERO,
        "ear_verif_subsistema_percentual": NUMERO,
    },
    codigos={"id_subsistema": _SUB},
    coluna_tempo="ear_data",
    passo_minutos=1440,
    chave=("ear_data", "id_subsistema"),
)

ENA = Conjunto(
    id="ena-diario-por-subsistema",
    pasta="ena_subsistema_di",
    titulo="Energia natural afluente (ENA) diária por subsistema",
    inicio=date(2000, 1, 1),
    colunas={
        "id_subsistema": TEXTO,
        "ena_data": DATA,
        "ena_bruta_regiao_mwmed": NUMERO,
        "ena_bruta_regiao_percentualmlt": NUMERO,
        "ena_armazenavel_regiao_mwmed": NUMERO,
        "ena_armazenavel_regiao_percentualmlt": NUMERO,
    },
    codigos={"id_subsistema": _SUB},
    coluna_tempo="ena_data",
    passo_minutos=1440,
    chave=("ena_data", "id_subsistema"),
)

INTERCAMBIO = Conjunto(
    id="intercambio-nacional",
    pasta="intercambio_nacional_ho",
    titulo="Intercâmbio horário entre subsistemas",
    inicio=date(2023, 1, 1),
    colunas={
        "din_instante": INSTANTE,
        "id_subsistema_origem": TEXTO,
        "id_subsistema_destino": TEXTO,
        "val_intercambiomwmed": NUMERO,
        "val_intercambioprogmwmed": NUMERO,
    },
    codigos={"id_subsistema_origem": _SUB, "id_subsistema_destino": _SUB},
    # O programado só aparece nos arquivos a partir de 2026.
    opcionais_ate={"val_intercambioprogmwmed": date(2026, 1, 1)},
    chave=("din_instante", "id_subsistema_origem", "id_subsistema_destino"),
)

CONJUNTOS: tuple[Conjunto, ...] = (
    CMO,
    CARGA,
    GERACAO,
    CORTE_EOLICA,
    CORTE_SOLAR,
    EAR,
    ENA,
    INTERCAMBIO,
)
POR_ID = {c.id: c for c in CONJUNTOS}


def conferir_ids(ids: Iterable[str]) -> tuple[str, ...]:
    """Os ids pedidos, sem repetição, na ordem de CONJUNTOS. Um id desconhecido
    é erro: sem isso, um nome digitado errado viraria uma coleta vazia."""
    pedidos = set(ids)
    desconhecidos = sorted(pedidos - POR_ID.keys())
    if desconhecidos:
        raise ValueError(
            f"conjunto desconhecido: {', '.join(map(repr, desconhecidos))}. Conhecidos: {', '.join(POR_ID)}"
        )
    return tuple(c.id for c in CONJUNTOS if c.id in pedidos)


# Dia que cada conjunto deve cobrir em cada coleta agendada, em dias antes da
# data da coleta (horário de Brasília). Observado em 19/12/2026 na publicação
# das 12h: o CMO vai até 23h30 do mesmo dia; a curva de carga, até anteontem;
# as demais séries, até ontem.
DEFASAGEM_ESPERADA: dict[str, dict[str, int]] = {
    CMO.id: {"13h": 0, "21h30": 0},
    CARGA.id: {"13h": 2, "21h30": 2},
    GERACAO.id: {"13h": 1, "21h30": 1},
    CORTE_EOLICA.id: {"13h": 1, "21h30": 1},
    CORTE_SOLAR.id: {"13h": 1, "21h30": 1},
    EAR.id: {"13h": 1, "21h30": 1},
    ENA.id: {"13h": 1, "21h30": 1},
    INTERCAMBIO.id: {"13h": 1, "21h30": 1},
}
