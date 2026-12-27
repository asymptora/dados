"""Séries agregadas que vão para o git, uma pasta por série e um arquivo por mês.

Cada série declara as colunas, a ordem das linhas, a licença, a atribuição e o
método, gravados dentro de cada arquivo (ver saida.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from . import fontes as f

# Tipos de coluna das séries.
INSTANTE = "instante"  # início do intervalo, horário de Brasília (UTC-03:00)
DATA = "data"
TEXTO = "texto"
NUMERO = "numero"
INTEIRO = "inteiro"

LICENCA_PROPRIA = "Creative Commons Atribuição 4.0 Internacional (CC BY 4.0), Asymptora"
#: A última coluna de toda série; quem a preenche é qualidade.py.
QUALIDADE = "qualidade"
NOTA_QUALIDADE = "completo; parcial (faltam horas ou parte das usinas no dia, ou falta uma parcela do cálculo) ou suspeito (valor inesperado). O motivo está em qualidade/AAAA.csv, que também lista os dias sem dado."
FUSO = "Brasília (UTC-03:00); cada instante marca o início do intervalo."


@dataclass(frozen=True)
class Coluna:
    nome: str
    tipo: str
    casas: int = 0  # casas decimais, para NUMERO
    derivada: bool = False  # sai de outra coluna: não conta como revisão à parte


@dataclass(frozen=True)
class Serie:
    slug: str
    titulo: str
    colunas: tuple[Coluna, ...]
    chaves: tuple[str, ...]  # ordem das linhas
    coluna_tempo: str
    conjuntos: tuple[str, ...]  # ids dos conjuntos de origem
    licenca: str
    atribuicao: str
    metodo: tuple[str, ...]
    #: Descrições de coluna próprias da série, (coluna, descrição), que valem
    #: no lugar das de DESCRICOES. Só vão para a ficha; o cabeçalho dos
    #: arquivos não muda.
    descricoes: tuple[tuple[str, str], ...] = ()

    @property
    def pasta(self) -> str:
        return f"series/ons/{self.slug}"

    def nomes(self) -> list[str]:
        return [c.nome for c in self.colunas]

    def descricao(self, coluna: str) -> str:
        """A descrição da coluna nesta série: a própria, se houver, ou a geral."""
        return dict(self.descricoes).get(coluna) or DESCRICOES[coluna]


def _ons(slug, titulo, colunas, chaves, tempo, conjuntos, metodo, descricoes=()) -> Serie:
    return Serie(
        slug, titulo, (*colunas, Coluna(QUALIDADE, TEXTO)), tuple(chaves), tempo, tuple(conjuntos), f.LICENCA_ONS, f.ATRIBUICAO_ONS, tuple(metodo), tuple(descricoes)
    )


CMO_HORARIO = _ons(
    "cmo-horario",
    "CMO horário por subsistema",
    [Coluna("instante", INSTANTE), Coluna("subsistema", TEXTO), Coluna("cmo_rs_mwh", NUMERO, 2), Coluna("meias_horas", INTEIRO)],
    ["instante", "subsistema"],
    "instante",
    [f.CMO.id],
    [
        "CMO horário = média dos dois valores semi-horários da hora (cmo-semi-horario).",
        "O ONS publica o CMO já por subsistema: calcula o CMO por barramento com o DESSEM e o agrega por subsistema, ponderado pela carga de cada barramento.",
        "meias_horas: quantos valores semi-horários entraram na média (2 quando a hora está completa).",
        "É o CMO, não o PLD: o PLD é calculado pela CCEE e limitado pelo piso e pelo teto definidos pela ANEEL.",
    ],
)

CARGA_HORARIA = _ons(
    "carga-horaria",
    "Carga horária por subsistema",
    [Coluna("instante", INSTANTE), Coluna("subsistema", TEXTO), Coluna("carga_mwmed", NUMERO, 3)],
    ["instante", "subsistema"],
    "instante",
    [f.CARGA.id],
    ["Valores da curva de carga horária do ONS (curva-carga), sem alteração.", "A carga inclui a estimativa de MMGD desde 29/04/2023."],
)

GERACAO_HORARIA = _ons(
    "geracao-horaria",
    "Geração horária por subsistema e fonte",
    [Coluna("instante", INSTANTE), Coluna("subsistema", TEXTO), Coluna("fonte", TEXTO), Coluna("geracao_mwmed", NUMERO, 3)],
    ["instante", "subsistema", "fonte"],
    "instante",
    [f.GERACAO.id],
    [
        "Soma da geração por usina (geracao-usina-2) por subsistema, hora e fonte.",
        "fonte: hidraulica, termica, nuclear, eolica, solar (centralizada) e mmgd.",
        "mmgd: modalidade 'Pequenas Usinas (MMGD)', estimada pelo ONS a partir de dados meteorológicos de previsão; não é medida.",
    ],
    [("fonte", "Fonte de geração: hidraulica, termica, nuclear, eolica, solar (centralizada) ou mmgd (estimativa do ONS)")],
)

CARGA_LIQUIDA_HORARIA = Serie(
    "carga-liquida-horaria",
    "Carga líquida horária e rampa por subsistema e no SIN",
    (
        Coluna("instante", INSTANTE),
        Coluna("subsistema", TEXTO),
        Coluna("carga_mwmed", NUMERO, 3),
        Coluna("eolica_mwmed", NUMERO, 3),
        Coluna("solar_mwmed", NUMERO, 3),
        Coluna("mmgd_mwmed", NUMERO, 3),
        Coluna("carga_liquida_mwmed", NUMERO, 3),
        Coluna("rampa_mw_h", NUMERO, 3),
        Coluna(QUALIDADE, TEXTO),
    ),
    ("instante", "subsistema"),
    "instante",
    (f.CARGA.id, f.GERACAO.id),
    LICENCA_PROPRIA,
    "Asymptora, a partir de dados do ONS (curva-carga e geracao-usina-2). " + f.ATRIBUICAO_ONS,
    (
        "carga líquida(h) = carga(h) − eólica(h) − solar centralizada(h) − MMGD estimada(h), a partir de 29/04/2023.",
        "rampa(h) = carga líquida(h) − carga líquida(h − 1), em MW/h; vazia quando falta a hora anterior.",
        "A MMGD é subtraída porque a carga a inclui desde 29/04/2023. A MMGD é estimada pelo ONS com dados meteorológicos de previsão, não medida; a carga líquida e as rampas herdam essa incerteza.",
        "SIN: soma dos quatro subsistemas, só nas horas em que os quatro estão presentes.",
        "A carga líquida e a rampa ficam vazias na hora em que o ONS não publicou a eólica, a solar ou a MMGD, ou publicou só parte delas; os dias estão em qualidade/AAAA.csv.",
    ),
    (
        (
            "subsistema",
            "SE (Sudeste/Centro-Oeste), S (Sul), NE (Nordeste), N (Norte) ou SIN (soma dos quatro, só nas horas em que os quatro estão presentes)",
        ),
    ),
)

CORTES_USINA_DIARIO = _ons(
    "cortes-usina-diario",
    "Cortes de geração eólica e solar por usina e dia (constrained-off)",
    [
        Coluna("data", DATA),
        Coluna("fonte", TEXTO),
        Coluna("subsistema", TEXTO),
        Coluna("uf", TEXTO),
        Coluna("usina", TEXTO),
        Coluna("id_ons", TEXTO),
        Coluna("ceg", TEXTO),
        Coluna("razao", TEXTO),
        Coluna("origem", TEXTO),
        Coluna("energia_nao_gerada_mwh", NUMERO, 3),
        Coluna("energia_nao_gerada_final_mwh", NUMERO, 3),
        Coluna("energia_nao_gerada_regra_atual_mwh", NUMERO, 3, derivada=True),
        Coluna("minutos_restricao", INTEIRO),
    ],
    ["data", "fonte", "subsistema", "id_ons", "usina", "razao", "origem"],
    "data",
    [f.CORTE_EOLICA.id, f.CORTE_SOLAR.id],
    [
        "energia_nao_gerada_mwh = soma da geração não realizada apurada (GNRa, em MWmed por meia hora) × 0,5 h.",
        "GNRa: diferença entre a geração de referência e a verificada nos períodos com limitação, zero quando negativa (dicionário de dados do ONS).",
        "energia_nao_gerada_final_mwh = a mesma soma com a geração não realizada apurada final (GNRaf), que parte da geração de referência final: não conta o que a usina não tinha máquina para gerar nem o que ela deixou de gerar abaixo do limite pedido pelo ONS.",
        "A GNRaf mudou de regra na fonte. Até 31/07/2025, a meia hora em que a usina gerou abaixo do limite pedido, além da tolerância, conta zero; desde 01/08/2025, só a diferença até o limite é descontada. Os dois trechos não são comparáveis sem ajuste (docs/notas/parcela-cortada.md).",
        "energia_nao_gerada_final_mwh fica vazia quando o ONS não publicou a GNRaf de alguma meia hora com corte.",
        "energia_nao_gerada_regra_atual_mwh = a energia final com a regra atual do ONS em todo o período, para comparar datas dos dois lados de 01/08/2025. Até 31/07/2025 e em 09/2026 é CALCULADA pela Asymptora, e não publicada pelo ONS: referência final = menor valor entre a geração de referência e a disponibilidade, menos (geração limitada - geração verificada) quando a usina gerou abaixo do limite além de 5% ou 5 MW, o que for menor (RO-AO.BR.13, revisão 09, item 5.2.2.10). Nos outros meses é igual a energia_nao_gerada_final_mwh.",
        "razao: REL (indisponibilidade externa, elétrica), CNF (confiabilidade), ENE (razão energética), PAR (parecer de acesso). origem: LOC (local) ou SIS (sistêmica).",
        "Só usinas das modalidades Tipo I, Tipo II-B e Tipo II-C, que são as que o ONS apura.",
    ],
    [
        ("fonte", "Fonte da usina com restrição: eolica ou solar"),
        ("origem", "Origem da restrição: LOC (local) ou SIS (sistêmica)"),
        ("energia_nao_gerada_mwh", "Energia não gerada por restrição no dia, em MWh, pela geração de referência (GNRa)"),
        ("energia_nao_gerada_final_mwh", "Energia não gerada por restrição no dia, em MWh, pela geração de referência final (GNRaf)"),
        ("energia_nao_gerada_regra_atual_mwh", "A energia final com a regra atual em todo o período, em MWh; calculada pela Asymptora até 31/07/2025 e em 09/2026"),
    ],
)

CORTES_HORARIO = _ons(
    "cortes-horario",
    "Cortes de geração eólica e solar por subsistema, hora e razão",
    [
        Coluna("instante", INSTANTE),
        Coluna("subsistema", TEXTO),
        Coluna("fonte", TEXTO),
        Coluna("razao", TEXTO),
        Coluna("energia_nao_gerada_mwh", NUMERO, 3),
        Coluna("energia_nao_gerada_final_mwh", NUMERO, 3),
        Coluna("energia_nao_gerada_regra_atual_mwh", NUMERO, 3, derivada=True),
    ],
    ["instante", "subsistema", "fonte", "razao"],
    "instante",
    [f.CORTE_EOLICA.id, f.CORTE_SOLAR.id],
    [
        "Soma da energia não gerada (GNRa × 0,5 h) por subsistema, hora, fonte e razão.",
        "energia_nao_gerada_final_mwh = a mesma soma com a geração não realizada apurada final (GNRaf), que não conta o que a usina não tinha máquina para gerar nem o que ela deixou de gerar abaixo do limite pedido pelo ONS.",
        "A GNRaf mudou de regra na fonte. Até 31/07/2025, a meia hora em que a usina gerou abaixo do limite pedido, além da tolerância, conta zero; desde 01/08/2025, só a diferença até o limite é descontada. Os dois trechos não são comparáveis sem ajuste (docs/notas/parcela-cortada.md).",
        "energia_nao_gerada_final_mwh fica vazia quando o ONS não publicou a GNRaf de alguma meia hora com corte.",
        "energia_nao_gerada_regra_atual_mwh = a energia final com a regra atual do ONS em todo o período, para comparar datas dos dois lados de 01/08/2025. Até 31/07/2025 e em 09/2026 é CALCULADA pela Asymptora, e não publicada pelo ONS: referência final = menor valor entre a geração de referência e a disponibilidade, menos (geração limitada - geração verificada) quando a usina gerou abaixo do limite além de 5% ou 5 MW, o que for menor (RO-AO.BR.13, revisão 09, item 5.2.2.10). Nos outros meses é igual a energia_nao_gerada_final_mwh.",
        "razao: REL (indisponibilidade externa, elétrica), CNF (confiabilidade), ENE (razão energética), PAR (parecer de acesso).",
    ],
    [
        ("fonte", "Fonte da usina com restrição: eolica ou solar"),
        ("energia_nao_gerada_mwh", "Energia não gerada por restrição na hora, em MWh, pela geração de referência (GNRa)"),
        ("energia_nao_gerada_final_mwh", "Energia não gerada por restrição na hora, em MWh, pela geração de referência final (GNRaf)"),
        ("energia_nao_gerada_regra_atual_mwh", "A energia final com a regra atual em todo o período, em MWh; calculada pela Asymptora até 31/07/2025 e em 09/2026"),
    ],
)

GERACAO_APURADA_HORARIA = _ons(
    "geracao-apurada-horaria",
    "Geração verificada das usinas eólicas e solares com apuração de restrição, por subsistema e hora",
    [Coluna("instante", INSTANTE), Coluna("subsistema", TEXTO), Coluna("fonte", TEXTO), Coluna("geracao_verificada_mwh", NUMERO, 3)],
    ["instante", "subsistema", "fonte"],
    "instante",
    [f.CORTE_EOLICA.id, f.CORTE_SOLAR.id],
    [
        "Soma da geração verificada (em MWmed por meia hora) × 0,5 h das usinas das modalidades Tipo I, Tipo II-B e Tipo II-C, em todas as horas, com restrição ou sem.",
        "São as mesmas usinas de cortes-horario. É o denominador da parcela cortada: energia não gerada ÷ (energia não gerada + geração verificada), somadas antes de dividir (docs/notas/parcela-cortada.md).",
        "Não é toda a geração eólica e solar do subsistema, que está em geracao-horaria.",
    ],
    [("fonte", "Fonte da usina: eolica ou solar")],
)

EAR_DIARIO = _ons(
    "ear-diario",
    "Energia armazenada (EAR) diária por subsistema",
    [
        Coluna("data", DATA),
        Coluna("subsistema", TEXTO),
        Coluna("ear_max_mwmes", NUMERO, 3),
        Coluna("ear_mwmes", NUMERO, 3),
        Coluna("ear_percentual", NUMERO, 4),
    ],
    ["data", "subsistema"],
    "data",
    [f.EAR.id],
    ["Valores do ONS (ear-diario-por-subsistema), sem alteração."],
)

ENA_DIARIO = _ons(
    "ena-diario",
    "Energia natural afluente (ENA) diária por subsistema",
    [
        Coluna("data", DATA),
        Coluna("subsistema", TEXTO),
        Coluna("ena_bruta_mwmed", NUMERO, 3),
        Coluna("ena_bruta_percentual_mlt", NUMERO, 4),
        Coluna("ena_armazenavel_mwmed", NUMERO, 3),
        Coluna("ena_armazenavel_percentual_mlt", NUMERO, 4),
    ],
    ["data", "subsistema"],
    "data",
    [f.ENA.id],
    ["Valores do ONS (ena-diario-por-subsistema), sem alteração. MLT: média de longo termo."],
)

INTERCAMBIO_HORARIO = _ons(
    "intercambio-horario",
    "Intercâmbio horário entre subsistemas",
    [
        Coluna("instante", INSTANTE),
        Coluna("origem", TEXTO),
        Coluna("destino", TEXTO),
        Coluna("verificado_mwmed", NUMERO, 3),
        Coluna("programado_mwmed", NUMERO, 3),
    ],
    ["instante", "origem", "destino"],
    "instante",
    [f.INTERCAMBIO.id],
    [
        "Valores do ONS (intercambio-nacional), sem alteração: soma das medidas de fluxo de potência ativa nas linhas de fronteira entre os subsistemas, no sentido origem → destino.",
        "O programado fica vazio antes de 2026: os arquivos do ONS de 2023 a 2025 trazem só o verificado.",
    ],
    [
        (
            "origem",
            "Subsistema de origem da linha. De 2023 a 2025, cada hora tem quatro pares fixos (N → NE, N → SE, NE → SE e SE → S) "
            "e o sentido do fluxo vem do sinal de verificado_mwmed; a partir de 2026, o par segue o sentido do fluxo verificado: "
            "a origem exporta",
        ),
        ("destino", "Subsistema de destino da linha; a convenção de cada período está em origem"),
        (
            "verificado_mwmed",
            "Intercâmbio verificado, em MWmed. De 2023 a 2025, com sinal: positivo no sentido origem → destino, "
            "negativo no sentido contrário; a partir de 2026, sempre positivo, no sentido origem → destino",
        ),
        (
            "programado_mwmed",
            "Intercâmbio programado, em MWmed, só a partir de 2026: positivo no sentido origem → destino da linha, "
            "negativo quando o programado era no sentido contrário ao verificado",
        ),
    ],
)

SERIES: tuple[Serie, ...] = (
    CMO_HORARIO,
    CARGA_HORARIA,
    GERACAO_HORARIA,
    CARGA_LIQUIDA_HORARIA,
    CORTES_USINA_DIARIO,
    CORTES_HORARIO,
    GERACAO_APURADA_HORARIA,
    EAR_DIARIO,
    ENA_DIARIO,
    INTERCAMBIO_HORARIO,
)

DESCRICOES = {
    "instante": "Início do intervalo, em horário de Brasília (UTC-03:00)",
    "qualidade": "completo, parcial ou suspeito; o motivo está em `qualidade/AAAA.csv`",
    "data": "Dia de referência",
    "subsistema": "SE (Sudeste/Centro-Oeste), S (Sul), NE (Nordeste) ou N (Norte)",
    "cmo_rs_mwh": "Custo marginal de operação, em R$/MWh",
    "meias_horas": "Quantos valores semi-horários entraram na média da hora",
    "carga_mwmed": "Carga, em MWmed",
    "fonte": "Fonte de geração",
    "geracao_mwmed": "Geração, em MWmed",
    "eolica_mwmed": "Geração eólica, em MWmed",
    "solar_mwmed": "Geração solar centralizada, em MWmed",
    "mmgd_mwmed": "Geração estimada de MMGD, em MWmed",
    "carga_liquida_mwmed": "Carga líquida, em MWmed",
    "rampa_mw_h": "Variação da carga líquida em relação à hora anterior, em MW/h",
    "uf": "Sigla do estado",
    "usina": "Nome da usina ou do conjunto de usinas no ONS",
    "id_ons": "Identificador da usina ou do conjunto no ONS",
    "ceg": "Código Único do Empreendimento de Geração (ANEEL); '-' para conjuntos",
    "razao": "Razão da restrição: REL, CNF, ENE ou PAR",
    "energia_nao_gerada_mwh": "Energia não gerada por restrição, em MWh",
    "energia_nao_gerada_final_mwh": "Energia não gerada por restrição, em MWh, pela geração de referência final",
    "energia_nao_gerada_regra_atual_mwh": "Energia não gerada final com a regra atual do ONS em todo o período, em MWh; calculada pela Asymptora até 31/07/2025 e em 09/2026",
    "geracao_verificada_mwh": "Geração verificada das usinas com apuração de restrição, em MWh",
    "minutos_restricao": "Minutos com restrição no dia",
    "ear_max_mwmes": "EAR máxima do subsistema, em MWmês",
    "ear_mwmes": "EAR verificada, em MWmês",
    "ear_percentual": "EAR verificada, em % da máxima",
    "ena_bruta_mwmed": "ENA bruta, em MWmed",
    "ena_bruta_percentual_mlt": "ENA bruta, em % da MLT",
    "ena_armazenavel_mwmed": "ENA armazenável, em MWmed",
    "ena_armazenavel_percentual_mlt": "ENA armazenável, em % da MLT",
    "destino": "Subsistema de destino do fluxo",
    "verificado_mwmed": "Intercâmbio verificado, em MWmed",
    "programado_mwmed": "Intercâmbio programado, em MWmed",
}
