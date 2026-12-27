"""Formato dos arquivos de página (esquemas/): cada esquema é válido e recusa o
que o contrato proíbe."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from coletor import qualidade, situacao

PASTA = Path(__file__).resolve().parent.parent / "esquemas"
PAGINAS = ["dia", "recentes", "preco", "operacao", "hidrologia", "distribuicao"]


def ler(arquivo: Path) -> dict:
    return json.loads(arquivo.read_text(encoding="utf-8"))


ESQUEMAS = {a.name.removesuffix(".schema.json"): ler(a) for a in sorted(PASTA.glob("*.schema.json"))}
REGISTRO = Registry().with_resources((e["$id"], Resource.from_contents(e)) for e in ESQUEMAS.values())


def erros(esquema: dict, valor) -> list[str]:
    return [f"{e.json_path}: {e.message}" for e in Draft202012Validator(esquema, registry=REGISTRO).iter_errors(valor)]


def definicao(nome: str, valor) -> list[str]:
    return erros({"$ref": f"{ESQUEMAS['comum']['$id']}#/$defs/{nome}"}, valor)


PERIODO = {"inicio": "2026-12-23", "fim": "2026-12-23"}
BASE = {"unidade": "GW", "periodo": PERIODO, "etiqueta": "calculado", "fonte": "ONS", "metodo": "carga-liquida"}


class Esquemas(unittest.TestCase):
    def test_um_esquema_valido_por_pagina(self):
        self.assertEqual(sorted(ESQUEMAS), sorted(["comum", *PAGINAS]))
        for nome, esquema in ESQUEMAS.items():
            with self.subTest(nome):
                Draft202012Validator.check_schema(esquema)
                self.assertTrue(esquema["$id"].endswith(f"/esquemas/{nome}.schema.json"))

    def test_situacoes_iguais_as_da_coleta(self):
        comum = ESQUEMAS["comum"]["$defs"]["situacao_do_conjunto"]["properties"]["situacao"]["enum"]
        self.assertEqual(comum, [situacao.EM_DIA, situacao.AGUARDANDO, situacao.NAO_PUBLICOU, situacao.INCOMPLETO, situacao.FORA_DO_AR, situacao.FALHA_NOSSA])
        lacunas = ESQUEMAS["recentes"]["properties"]["lacunas"]["items"]["properties"]["situacao"]["enum"]
        self.assertEqual(lacunas, [qualidade.AUSENTE, qualidade.PARCIAL, qualidade.SUSPEITO])

    def test_indicador(self):
        certo = {"valor": 11.29, **BASE}
        self.assertEqual(definicao("indicador", certo), [])
        self.assertEqual(definicao("indicador", certo | {"valor": None, "motivo": "a fonte não publicou o dia"}), [])
        for nome, errado in {
            "vazio sem motivo": certo | {"valor": None},
            "valor em texto": certo | {"valor": "11,29"},
            "etiqueta desconhecida": certo | {"etiqueta": "provisório"},
            "campo desconhecido": certo | {"variacao": 2},
            "sem unidade": {k: v for k, v in certo.items() if k != "unidade"},
            "travessão": certo | {"recorte": "SE/CO \u2014 SIN"},
            "data em outro formato": certo | {"periodo": {"inicio": "23/12/2026", "fim": "23/12/2026"}},
        }.items():
            with self.subTest(nome):
                self.assertTrue(definicao("indicador", errado))

    def test_referencia_vazia_diz_o_motivo(self):
        vazia = {"descricao": "13 quartas-feiras anteriores", "minimo": None, "mediana": None, "maximo": None, "amostra": None}
        self.assertTrue(definicao("referencia", vazia))
        self.assertEqual(definicao("referencia", vazia | {"motivo": "cálculo ainda não existe"}), [])

    def test_valor_com_faixa_diz_a_posicao(self):
        faixa = {"descricao": "30 dias até a data", "minimo": 9.8, "mediana": 12.1, "maximo": 15.0, "amostra": 30}
        posicao = {"posicao": {"situacao": "dentro", "percentil": 40}}
        self.assertTrue(definicao("indicador", {"valor": 11.29, **BASE, "referencia": faixa}))
        self.assertEqual(definicao("indicador", {"valor": 11.29, **BASE, "referencia": faixa | posicao}), [])
        self.assertEqual(definicao("indicador", {"valor": None, "motivo": "a fonte não publicou o dia", **BASE, "referencia": faixa}), [])

    def test_serie_toda_vazia_diz_o_motivo(self):
        serie = {"id": "carga", "rotulo": "carga", "valores": [75.1, None]}
        self.assertEqual(definicao("serie", serie), [])
        self.assertTrue(definicao("serie", serie | {"valores": [None, None]}))
        self.assertTrue(definicao("serie", serie | {"id": "carga líquida"}))

    def test_situacao_fora_do_normal_diz_o_motivo(self):
        item = {"fonte": "ONS", "conjunto": "curva-carga", "situacao": "em_dia", "motivo": None}
        self.assertEqual(definicao("situacao_do_conjunto", item), [])
        self.assertTrue(definicao("situacao_do_conjunto", item | {"situacao": "nao_publicou"}))

    def test_fonte_fora_do_ar_diz_a_que_horas_procuramos(self):
        item = {"fonte": "ONS", "conjunto": "curva-carga", "situacao": "fora_do_ar", "motivo": "sem resposta"}
        self.assertTrue(definicao("situacao_do_conjunto", item))
        self.assertEqual(definicao("situacao_do_conjunto", item | {"tentativas_em": ["2026-12-26T13:07:40-03:00", "2026-12-26T14:07:41-03:00"]}), [])
        self.assertTrue(definicao("situacao_do_conjunto", item | {"tentativas_em": ["13h07"]}))

    def test_instante_traz_o_horario_de_brasilia(self):
        self.assertEqual(definicao("instante", "2026-12-26T16:07:40-03:00"), [])
        self.assertTrue(definicao("instante", "2026-12-26T19:07:40Z"))


def desencontros(o: dict) -> list[str]:
    """As regras que o JSON Schema não expressa."""
    achados = []
    if (com := sorted(x["fonte"] for x in o["licencas"])) != (pede := sorted({x["fonte"] for x in o["situacao"]})):
        achados.append(f"licenças de {com} para as fontes {pede}")
    for nome, g in o["graficos"].items():
        achados += [f"{nome}, {s['id']}: {len(s['valores'])} valores para {len(g['eixo'])} itens" for s in g["series"] if len(s["valores"]) != len(g["eixo"])]
    for nome, t in o["tabelas"].items():
        achados += [f"{nome}: linha com {len(l)} células" for l in t["linhas"] if len(l) != len(t["colunas"])]
    for grupo in ("indicadores", "graficos", "tabelas"):
        achados += [f"{nome}: período invertido" for nome, x in o[grupo].items() if x["periodo"]["inicio"] > x["periodo"]["fim"]]
    for nome, i in o["indicadores"].items():
        faixa = [v for v in (i.get("referencia", {}).get(k) for k in ("minimo", "mediana", "maximo")) if v is not None]
        achados += [f"{nome}: faixa fora de ordem"] if faixa != sorted(faixa) else []
    return achados


class Exemplos(unittest.TestCase):
    def setUp(self):
        self.exemplos = {p: ler(PASTA / "exemplos" / f"{p}.json") for p in PAGINAS}

    def test_um_exemplo_por_pagina_dentro_do_formato(self):
        self.assertEqual(sorted(a.stem for a in (PASTA / "exemplos").glob("*.json")), sorted(PAGINAS))
        for pagina, exemplo in self.exemplos.items():
            with self.subTest(pagina):
                self.assertEqual(erros(ESQUEMAS[pagina], exemplo), [])
                self.assertEqual(desencontros(exemplo), [])

    def test_motivos_vao_para_a_tela_com_acento(self):
        for pagina, exemplo in self.exemplos.items():
            for item in exemplo["situacao"]:
                with self.subTest(pagina, conjunto=item["conjunto"]):
                    self.assertNotRegex(item["motivo"] or "", r"geracao|hidraulica|termica|eolica|mmgd|sem linhas")

    def test_exemplo_errado_e_recusado(self):
        def muda(pagina, *caminho, valor=None):
            copia = json.loads(json.dumps(self.exemplos[pagina]))
            alvo = copia
            for chave in caminho[:-1]:
                alvo = alvo[chave]
            if valor is None:
                del alvo[caminho[-1]]
            else:
                alvo[caminho[-1]] = valor
            return erros(ESQUEMAS[pagina], copia)

        for nome, achados in {
            "sem o commit": muda("dia", "commit_dos_dados"),
            "sem a licença": muda("dia", "licencas"),
            "ANEEL fora da ODbL": muda("distribuicao", "licencas", 0, "endereco", valor="https://creativecommons.org/licenses/by/4.0/"),
            "página trocada": muda("preco", "pagina", valor="hidrologia"),
            "indicador que falta": muda("operacao", "indicadores", "maior_rampa"),
            "indicador a mais": muda("operacao", "indicadores", "outro", valor=self.exemplos["operacao"]["indicadores"]["maior_rampa"]),
            "gráfico que falta": muda("hidrologia", "graficos", "armazenamento-s"),
            "série com outro nome": muda("dia", "graficos", "corte-por-fonte", "series", 0, "id", valor="vento"),
            "série que falta": muda("dia", "graficos", "corte-por-fonte", "series", 1),
            "coluna com outro nome": muda("distribuicao", "tabelas", "continuidade-por-estado", "colunas", 0, "id", valor="estado"),
            "intervalo sem o método": muda("operacao", "tabelas", "rampa-por-ano", "intervalo"),
            "campo solto no topo": muda("recentes", "observacao", valor="x"),
            "versão desconhecida": muda("dia", "versao_do_esquema", valor="3.0"),
        }.items():
            with self.subTest(nome):
                self.assertTrue(achados)

    def test_desencontros_sao_percebidos(self):
        for pagina, estraga in {
            "recentes": lambda o: o["licencas"].pop(),
            "dia": lambda o: o["graficos"]["corte-por-fonte"]["series"][0]["valores"].pop(),
            "distribuicao": lambda o: o["tabelas"]["continuidade-por-estado"]["linhas"][0].pop(),
            "preco": lambda o: o["indicadores"]["pld_medio"]["periodo"].update(fim="2025-01-01"),
            "hidrologia": lambda o: o["indicadores"]["armazenamento_sin"]["referencia"].update(minimo=99),
        }.items():
            with self.subTest(pagina):
                copia = json.loads(json.dumps(self.exemplos[pagina]))
                estraga(copia)
                self.assertEqual(len(desencontros(copia)), 1)


if __name__ == "__main__":
    unittest.main()
