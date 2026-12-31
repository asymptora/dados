"""Glossário: todo termo tem tradução, definição e fonte, e toda coluna citada existe nas séries."""

from __future__ import annotations

import csv
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "referencias" / "glossario"
SERIES = RAIZ / "series"
LIMITES = RAIZ / "referencias" / "limites-pld.csv"
CABECALHO = ["termo", "sigla", "traducao", "definicao", "coluna", "fonte_da_traducao"]


def _linhas(arquivo: Path) -> list[dict[str, str]]:
    with arquivo.open(encoding="utf-8", newline="") as f:
        leitor = csv.DictReader(linha for linha in f if not linha.startswith("#"))
        linhas = list(leitor)
    if leitor.fieldnames != CABECALHO:
        raise AssertionError(f"{arquivo.name}: cabeçalho {leitor.fieldnames}")
    return linhas


class Glossario(unittest.TestCase):
    def setUp(self):
        self.linhas = [(a.name, l) for a in sorted(PASTA.glob("*.csv")) for l in _linhas(a)]

    def test_todo_termo_tem_traducao_definicao_e_fonte(self):
        self.assertTrue(self.linhas)
        for arquivo, linha in self.linhas:
            with self.subTest(arquivo=arquivo, termo=linha["termo"]):
                self.assertNotIn(None, linha, "coluna a mais")
                for campo in ("termo", "traducao", "definicao", "fonte_da_traducao"):
                    self.assertTrue((linha[campo] or "").strip(), campo)

    def test_termo_e_sigla_nao_se_repetem(self):
        for campo in ("termo", "sigla"):
            valores = [l[campo].lower() for _, l in self.linhas if l[campo]]
            self.assertEqual(sorted(valores), sorted(set(valores)), campo)

    def test_coluna_citada_existe_nas_series(self):
        existentes = {c for ficha in SERIES.glob("*/*/README.md") for c in re.findall(r"^\| `(\w+)` \|", ficha.read_text(encoding="utf-8"), re.M)}
        existentes |= set(next(l for l in LIMITES.read_text(encoding="utf-8").splitlines() if not l.startswith("#")).split(","))
        for arquivo, linha in self.linhas:
            for coluna in filter(None, linha["coluna"].split(";")):
                with self.subTest(arquivo=arquivo, termo=linha["termo"]):
                    self.assertIn(coluna, existentes)


if __name__ == "__main__":
    unittest.main()
