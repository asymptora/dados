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

    def test_serie_toda_vazia_diz_o_motivo(self):
        serie = {"id": "carga", "rotulo": "carga", "valores": [75.1, None]}
        self.assertEqual(definicao("serie", serie), [])
        self.assertTrue(definicao("serie", serie | {"valores": [None, None]}))
        self.assertTrue(definicao("serie", serie | {"id": "carga líquida"}))

    def test_situacao_fora_do_normal_diz_o_motivo(self):
        item = {"fonte": "ONS", "conjunto": "curva-carga", "situacao": "em_dia", "motivo": None}
        self.assertEqual(definicao("situacao_do_conjunto", item), [])
        self.assertTrue(definicao("situacao_do_conjunto", item | {"situacao": "nao_publicou"}))

    def test_instante_traz_o_horario_de_brasilia(self):
        self.assertEqual(definicao("instante", "2026-12-26T16:07:40-03:00"), [])
        self.assertTrue(definicao("instante", "2026-12-26T19:07:40Z"))


if __name__ == "__main__":
    unittest.main()
