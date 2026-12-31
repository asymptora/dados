"""Metadados abertos: dentro do padrão, em dia com as fichas e de acordo com os próprios dados."""

from __future__ import annotations

import csv
import json
import re
import unittest
from datetime import date, datetime
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from coletor import metadados

RAIZ = Path(__file__).resolve().parent.parent
LEITURA = {"datetime": datetime.fromisoformat, "date": date.fromisoformat, "integer": int, "number": float, "string": str}


def ultimo_arquivo(pasta: Path) -> list[dict[str, str]]:
    arquivo = max(pasta.rglob("*.csv"), key=lambda p: p.stem)
    with arquivo.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(l for l in f if not l.startswith("#")))


class Metadados(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dados = metadados.oemetadata(RAIZ)
        cls.vocabulario = metadados.glossario(RAIZ)
        cls.termos = {c["@id"] for c in cls.vocabulario["@graph"]}

    def test_segue_o_esquema_do_padrao(self):
        esquema = json.loads((RAIZ / "esquemas" / "externos" / "oemetadata-2.0.4.schema.json").read_text(encoding="utf-8"))
        erros = [f"{'/'.join(map(str, e.path))}: {e.message}" for e in Draft202012Validator(esquema, format_checker=FormatChecker()).iter_errors(self.dados)]
        self.assertEqual(erros, [])

    def test_os_arquivos_estao_em_dia(self):
        self.assertEqual(metadados.desatualizados(RAIZ), [])

    def test_todas_as_series_com_fonte_licenca_e_colunas(self):
        self.assertEqual(len(self.dados["resources"]), len(list((RAIZ / "series").glob("*/*/"))))
        for r in self.dados["resources"]:
            with self.subTest(r["name"]):
                self.assertTrue(r["sources"] and r["licenses"][0]["attribution"] and r["schema"]["fields"])

    def test_as_colunas_e_os_tipos_sao_os_do_arquivo(self):
        for pasta, r in zip(metadados.pastas(RAIZ), self.dados["resources"], strict=True):
            linhas, campos = ultimo_arquivo(pasta), r["schema"]["fields"]
            with self.subTest(r["name"]):
                self.assertEqual(list(linhas[0]), [c["name"] for c in campos])
                for c in campos:
                    valores = {l[c["name"]] for l in linhas}
                    if not c["nullable"]:
                        self.assertNotIn("", valores, c["name"])
                    for valor in valores - {""}:
                        LEITURA[c["type"]](valor)

    def test_a_chave_identifica_a_linha(self):
        for pasta, r in zip(metadados.pastas(RAIZ), self.dados["resources"], strict=True):
            linhas = ultimo_arquivo(pasta)
            with self.subTest(r["name"]):
                self.assertEqual(len({tuple(l[c] for c in r["schema"]["primaryKey"]) for l in linhas}), len(linhas))

    def test_toda_referencia_existe(self):
        for r in self.dados["resources"]:
            for c in r["schema"]["fields"]:
                for referencia in c.get("isAbout", []) + c.get("valueReference", []):
                    with self.subTest(serie=r["name"], coluna=c["name"]):
                        self.assertRegex(referencia["@id"], rf"^{re.escape(metadados.OEO)}OEO_[0-9]{{8}}$|^{re.escape(metadados.VOCABULARIO)}#")
                        if "#" in referencia["@id"]:
                            self.assertIn(referencia["@id"], self.termos)

    def test_o_vocabulario_tem_todo_o_glossario(self):
        linhas = sum(sum(not l.startswith("#") for l in a.read_text(encoding="utf-8").splitlines()) - 1 for a in (RAIZ / "referencias" / "glossario").glob("*.csv"))
        self.assertEqual(len(self.termos), linhas + 1, "um endereço por termo, mais o do vocabulário")
        ligados = {c["@id"].rsplit("#")[-1] for c in self.vocabulario["@graph"] if any(k.endswith("Match") for k in c)}
        self.assertEqual(ligados, set(metadados.CORRESPONDENCIAS), "correspondência sem termo no glossário")


if __name__ == "__main__":
    unittest.main()
