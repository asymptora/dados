"""Metadados que um programa lê, em metadados/.

- `oemetadata.json`: as séries no Open Energy Metadata 2.0, o padrão aberto da área de energia, que
  segue as especificações do Frictionless Data Package. Sai das fichas (README.md de cada série), para
  não haver duas descrições da mesma coluna.
- `glossario.jsonld`: o glossário como vocabulário SKOS, do W3C, com a ligação para a Open Energy Ontology
  (OEO) onde há termo equivalente ou mais amplo.

Os dois são gerados; o CI confere que estão em dia. Nenhum valor das séries passa por aqui.
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from pathlib import Path

PASTA = "metadados"
REPOSITORIO = "https://github.com/asymptora/dados"
OEO = "https://openenergyplatform.org/ontology/oeo/"
VOCABULARIO = f"{REPOSITORIO}/blob/main/{PASTA}/glossario.jsonld"
AUTORES = (("Higor Cazuza", "0009-0003-0728-8764"), ("Janaína Cazuza", "0009-0003-3695-8237"))
CC_BY = ("CC-BY-4.0", "Creative Commons Attribution 4.0 International", "https://creativecommons.org/licenses/by/4.0/")
ODBL = ("ODbL-1.0", "Open Data Commons Open Database License 1.0", "https://opendatacommons.org/licenses/odbl/1-0/")
#: O portal do ONS diz "Creative Commons Atribuição", sem a versão.
CC_BY_ONS = ("CC-BY", "Creative Commons Attribution, version not stated by the source", "https://dados.ons.org.br/")

#: Termos da OEO, lidos na versão 2.15.0 em 31/12/2026: nome e identificador.
TERMOS_OEO = {
    "electricity demand": "OEO_00320062",
    "curtailment": "OEO_00020107",
    "power value": "OEO_00010157",
    "electrical energy amount value": "OEO_00020204",
    "wind energy transformation": "OEO_00020043",
    "solar energy transformation": "OEO_00020046",
    "ramping": "OEO_00260001",
    "marginal cost": "OEO_00040008",
    "electricity price": "OEO_00020117",
    "energy storage content": "OEO_00330012",
    "energy storage capacity": "OEO_00230000",
    "nameplate capacity": "OEO_00230003",
    "time stamp": "OEO_00140043",
    "wind energy": "OEO_00000446",
    "solar energy": "OEO_00000384",
    "hydro energy": "OEO_00000218",
    "nuclear fuel": "OEO_00000302",
}

#: Assunto de cada coluna. "É sobre" não quer dizer "é igual a": a definição exata está na descrição.
#: Um nome da OEO, ou um termo do nosso glossário, com "#".
SOBRE = {
    "instante": ("time stamp",),
    "carga_mwmed": ("electricity demand", "power value", "#carga"),
    "geracao_mwmed": ("power value",),
    "eolica_mwmed": ("wind energy transformation", "power value", "#geracao-eolica"),
    "solar_mwmed": ("solar energy transformation", "power value", "#geracao-solar-centralizada"),
    "mmgd_mwmed": ("power value", "#micro-e-minigeracao-distribuida"),
    "carga_liquida_mwmed": ("power value", "#carga-liquida"),
    "rampa_mw_h": ("ramping", "#rampa"),
    "cmo_rs_mwh": ("marginal cost", "#custo-marginal-de-operacao"),
    "pld_rs_mwh": ("electricity price", "#preco-de-liquidacao-das-diferencas"),
    "razao": ("curtailment", "#razao-da-restricao"),
    "energia_nao_gerada_mwh": ("curtailment", "electrical energy amount value", "#energia-nao-gerada"),
    "energia_nao_gerada_final_mwh": ("curtailment", "electrical energy amount value", "#energia-nao-gerada"),
    "energia_nao_gerada_regra_atual_mwh": ("curtailment", "electrical energy amount value", "#energia-nao-gerada"),
    "minutos_restricao": ("curtailment",),
    "geracao_verificada_mwh": ("electrical energy amount value", "#geracao-verificada"),
    "ear_max_mwmes": ("energy storage capacity", "#energia-armazenada"),
    "ear_mwmes": ("energy storage content", "#energia-armazenada"),
    "ear_percentual": ("energy storage content", "#energia-armazenada"),
    "verificado_mwmed": ("power value", "#intercambio"),
    "programado_mwmed": ("power value", "#intercambio"),
    "potencia_kw": ("nameplate capacity", "#potencia-instalada"),
    "ena_bruta_mwmed": ("power value", "#energia-natural-afluente"),
    "ena_bruta_percentual_mlt": ("#energia-natural-afluente", "#media-de-longo-termo"),
    "ena_armazenavel_mwmed": ("power value", "#ena-armazenavel"),
    "ena_armazenavel_percentual_mlt": ("#ena-armazenavel", "#media-de-longo-termo"),
    "subsistema": ("#subsistema",),
    "submercado": ("#submercado",),
    "dec_horas": ("#duracao-equivalente-de-interrupcao-por-unidade-consumidora",),
    "fec_interrupcoes": ("#frequencia-equivalente-de-interrupcao-por-unidade-consumidora",),
    "dec_limite_horas": ("#limite-de-dec-e-de-fec",),
    "fec_limite_interrupcoes": ("#limite-de-dec-e-de-fec",),
    "consumidores": ("#unidade-consumidora",),
    "ucs_recebem_credito": ("#unidade-consumidora",),
}
#: Valor da coluna `fonte` e o termo da OEO. Térmica, MMGD e outras não têm um termo que baste.
FONTES = {"eolica": "wind energy", "solar": "solar energy", "hidraulica": "hydro energy", "nuclear": "nuclear fuel"}

#: Tema da Open Energy Platform. O que não está aqui é "supply".
TEMAS = {"carga-horaria": "demand", "carga-liquida-horaria": "demand", "intercambio-horario": "grid", "continuidade-uf": "grid", "cmo-horario": "economy", "pld-horario": "economy"}

#: Unidade pelo fim do nome da coluna, do mais longo para o mais curto.
UNIDADES = (
    ("_rs_mwh", "BRL/MWh"),
    ("_percentual_mlt", "% of long-term average"),
    ("_mw_h", "MW/h"),
    ("_mwmed", "MW"),
    ("_mwmes", "MW month"),
    ("_percentual", "%"),
    ("_mwh", "MWh"),
    ("_kw", "kW"),
    ("_horas", "h"),
    ("minutos_restricao", "min"),
)
TEXTOS = {"subsistema", "submercado", "origem", "destino", "fonte", "razao", "uf", "regiao", "usina", "id_ons", "ceg", "qualidade", "periodo"}
INTEIROS = {"meias_horas", "minutos_restricao", "meses", "empreendimentos", "ucs_recebem_credito"}

#: Correspondência do glossário com a OEO, na linguagem do SKOS: `closeMatch` é quase o mesmo;
#: `broadMatch`, um termo mais amplo; `relatedMatch`, um assunto ligado.
CORRESPONDENCIAS = {
    "corte-de-geracao": ("closeMatch", "curtailment"),
    "rampa": ("closeMatch", "ramping"),
    "potencia-instalada": ("closeMatch", "nameplate capacity"),
    "carga": ("relatedMatch", "electricity demand"),
    "energia-nao-gerada": ("relatedMatch", "curtailment"),
    "custo-marginal-de-operacao": ("broadMatch", "marginal cost"),
    "preco-de-liquidacao-das-diferencas": ("broadMatch", "electricity price"),
    "energia-armazenada": ("broadMatch", "energy storage content"),
}


def apelido(termo: str) -> str:
    """"Carga líquida" vira "carga-liquida": o fim do endereço do termo."""
    sem_acento = unicodedata.normalize("NFKD", termo).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")


def _secao(texto: str, nome: str) -> str:
    return texto.split(f"## {nome}\n", 1)[1].split("\n## ", 1)[0]


def _tipo(coluna: str) -> str:
    if coluna == "instante":
        return "datetime"
    if coluna == "data":
        return "date"
    return "string" if coluna in TEXTOS else "integer" if coluna in INTEIROS else "number"


def _unidade(coluna: str) -> str | None:
    if coluna in INTEIROS and coluna != "minutos_restricao":
        return None  # contagem
    return next((unidade for fim, unidade in UNIDADES if coluna.endswith(fim)), None)


def _referencia(nome: str) -> dict:
    if nome.startswith("#"):
        return {"name": nome[1:].replace("-", " "), "@id": VOCABULARIO + nome}
    return {"name": nome, "@id": OEO + TERMOS_OEO[nome]}


def _campo(coluna: str, descricao: str, chaves: set[str]) -> dict:
    campo = {"name": coluna, "description": descricao, "type": _tipo(coluna), "nullable": coluna not in chaves, "unit": _unidade(coluna)}
    if coluna in SOBRE:
        campo["isAbout"] = [_referencia(nome) for nome in SOBRE[coluna]]
    if coluna == "fonte":
        campo["valueReference"] = [{"value": valor, **_referencia(nome)} for valor, nome in FONTES.items() if valor in descricao]
    return campo


def _chaves(colunas: list[str]) -> list[str]:
    """As colunas que, juntas, identificam a linha: tempo, área, fonte, usina e razão."""
    return [c for c in colunas if c in {"instante", "data", "periodo", "subsistema", "submercado", "uf", "origem", "destino", "fonte", "usina", "id_ons", "razao"}]


def _inicio(pasta: Path) -> str:
    primeiro = min(p.stem for p in pasta.rglob("*.csv"))
    return f"{primeiro if '-' in primeiro else primeiro + '-01'}-01T00:00:00-03:00"


def recurso(raiz: Path, pasta: Path) -> dict:
    """Uma série, descrita a partir da ficha dela."""
    ficha = (pasta / "README.md").read_text(encoding="utf-8")
    origem, slug = pasta.parent.name, pasta.name
    colunas = re.findall(r"^\| `(\w+)` \| (.+) \|$", _secao(ficha, "Colunas"), re.M)
    chaves = _chaves([c for c, _ in colunas])
    dono, atribuicao = origem.upper(), re.search(r"Atribuição: (.+)", ficha).group(1)
    nome, titulo, endereco = ODBL if origem == "aneel" else CC_BY if origem == "ccee" or "Asymptora" in _secao(ficha, "Licença").split("Atribuição:")[0] else CC_BY_ONS
    licenca = {"name": nome, "title": titulo, "path": endereco, "attribution": atribuicao}
    fontes = re.findall(rf"^- {dono}, (.+?):? (?:\[.+?\])?\((https?://[^)]+)\)", _secao(ficha, "Fonte"), re.M)
    hora = "instante" in dict(colunas)
    passo = ("1", "hour") if hora else ("1", "day") if "data" in dict(colunas) else ("1", "month")
    return {
        "@id": f"{REPOSITORIO}/tree/main/series/{origem}/{slug}",
        "name": slug.replace("-", "_"),
        "topics": [TEMAS.get(slug, "supply")],
        "title": ficha.splitlines()[0].removeprefix("# "),
        "path": f"{REPOSITORIO}/tree/main/series/{origem}/{slug}",
        "description": "Um CSV por mês, AAAA/AAAA-MM.csv." if "um por mês" in ficha else "Um CSV por ano, AAAA.csv.",
        "languages": ["pt-BR"],
        "context": {"title": "Asymptora", "homepage": "https://www.asymptora.com", "documentation": f"{REPOSITORIO}/blob/main/docs/ficha-do-conjunto.md", "sourceCode": REPOSITORIO, "contact": "contact@asymptora.com"},
        "spatial": {"extent": {"name": "Brazil", "@id": "https://www.wikidata.org/wiki/Q155"}},
        "temporal": {"timeseries": [{"start": _inicio(pasta), "end": None, "resolutionValue": passo[0], "resolutionUnit": passo[1], "alignment": "left"}]},
        "sources": [{"title": f"{dono}, {t}", "path": e, "sourceLicenses": [{**licenca, "attribution": atribuicao.split(";")[0]}] if nome != "CC-BY-4.0" or origem == "ccee" else [{"name": CC_BY_ONS[0], "title": CC_BY_ONS[1], "path": CC_BY_ONS[2]}]} for t, e in fontes],
        "licenses": [licenca],
        "contributors": [{"title": autor, "path": f"https://orcid.org/{orcid}", "organization": "Asymptora", "object": "data and metadata"} for autor, orcid in AUTORES],
        "type": "table",
        "format": "CSV",
        "encoding": "UTF-8",
        "schema": {"fields": [_campo(c, d.replace("`", ""), set(chaves)) for c, d in colunas], "primaryKey": chaves},
        "dialect": {"delimiter": ",", "decimalSeparator": "."},
    }


def pastas(raiz: Path) -> list[Path]:
    return sorted(p.parent for p in (raiz / "series").glob("*/*/README.md"))


def oemetadata(raiz: Path) -> dict:
    return {
        "@context": "https://raw.githubusercontent.com/OpenEnergyPlatform/oemetadata/production/oemetadata/v2/v20/context.json",
        "name": "asymptora_dados",
        "title": "Asymptora: dados. Séries públicas do setor elétrico brasileiro",
        "description": "Open data series on the Brazilian power sector, from ONS, CCEE and ANEEL, with quality flags and a log of revisions made by the source.",
        "@id": REPOSITORIO,
        "resources": [recurso(raiz, p) for p in pastas(raiz)],
        "metaMetadata": {"metadataVersion": "OEMetadata-2.0.4", "metadataLicense": {"name": "CC0-1.0", "title": "Creative Commons Zero v1.0 Universal", "path": "https://creativecommons.org/publicdomain/zero/1.0/"}},
    }


def glossario(raiz: Path) -> dict:
    conceitos = []
    for arquivo in sorted((raiz / "referencias" / "glossario").glob("*.csv")):
        with arquivo.open(encoding="utf-8", newline="") as f:
            for linha in csv.DictReader(x for x in f if not x.startswith("#")):
                nome = apelido(linha["termo"])
                conceito = {
                    "@id": f"{VOCABULARIO}#{nome}",
                    "@type": "skos:Concept",
                    "skos:inScheme": {"@id": VOCABULARIO},
                    "skos:prefLabel": [{"@language": "pt-BR", "@value": linha["termo"]}, {"@language": "en", "@value": linha["traducao"]}],
                    "skos:definition": {"@language": "pt-BR", "@value": linha["definicao"]},
                    "skos:note": {"@language": "pt-BR", "@value": f"Tradução: {linha['fonte_da_traducao']}"},
                }
                if linha["sigla"]:
                    conceito["skos:altLabel"] = {"@language": "pt-BR", "@value": linha["sigla"]}
                if nome in CORRESPONDENCIAS:
                    relacao, termo = CORRESPONDENCIAS[nome]
                    conceito[f"skos:{relacao}"] = {"@id": OEO + TERMOS_OEO[termo]}
                conceitos.append(conceito)
    esquema = {
        "@id": VOCABULARIO,
        "@type": "skos:ConceptScheme",
        "dct:title": [{"@language": "pt-BR", "@value": "Glossário da Asymptora"}, {"@language": "en", "@value": "Asymptora glossary of the Brazilian power sector"}],
        "dct:creator": [{"@id": f"https://orcid.org/{orcid}"} for _, orcid in AUTORES],
        "dct:license": {"@id": CC_BY[2]},
    }
    return {"@context": {"skos": "http://www.w3.org/2004/02/skos/core#", "dct": "http://purl.org/dc/terms/"}, "@graph": [esquema, *conceitos]}


def _textos(raiz: Path) -> dict[Path, str]:
    return {
        raiz / PASTA / nome: json.dumps(dados, ensure_ascii=False, indent=2) + "\n"
        for nome, dados in (("oemetadata.json", oemetadata(raiz)), ("glossario.jsonld", glossario(raiz)))
    }


def gerar(raiz: Path) -> list[Path]:
    """Grava os dois arquivos."""
    textos = _textos(raiz)
    for arquivo, texto in textos.items():
        arquivo.parent.mkdir(exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")
    return list(textos)


def desatualizados(raiz: Path) -> list[Path]:
    return [a for a, texto in _textos(raiz).items() if not a.exists() or a.read_text(encoding="utf-8") != texto]
