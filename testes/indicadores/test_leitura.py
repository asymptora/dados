"""Leitura das séries nos dois formatos."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from indicadores import leitura

RAIZ = Path(__file__).resolve().parent.parent.parent
TOPO = "# licença\n# método, com vírgula\n"


class Leitura(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)

    def gravar(self, caminho: str, texto: str) -> None:
        destino = self.raiz / "series" / caminho
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(TOPO + texto, encoding="utf-8")

    def ler(self, serie="ons/x", **k):
        return leitura.ler(serie, raiz=self.raiz, **k)

    def test_mensal_traz_a_marca_e_o_anual_vem_sem_ela(self):
        self.gravar("ons/x/2025.csv", "instante,subsistema,mw\n2025-12-31T23:00-03:00,SE,1.5\n")
        self.gravar("ons/x/2026/2026-01.csv", "instante,subsistema,mw,qualidade\n2026-01-01T00:00-03:00,SE,,parcial\n")
        t = self.ler()
        self.assertEqual(list(t.mw.isna()), [False, True])
        self.assertTrue(pd.isna(t.qualidade[0]), "sem marca não é completo")
        self.assertEqual(t.qualidade[1], "parcial")
        self.assertEqual((t.dia[1], t.hora[0]), (pd.Timestamp("2026-01-01"), 23))

    def test_com_os_dois_formatos_vale_o_mensal(self):
        self.gravar("ons/x/2026.csv", "data,v\n2026-01-01,1\n2026-02-01,2\n")
        self.gravar("ons/x/2026/2026-02.csv", "data,v,qualidade\n2026-02-01,20,completo\n")
        self.gravar("ons/x/2026/2026-01.csv", "data,v,qualidade\n2026-01-01,10,completo\n")
        self.gravar("ons/x/2026/notas.csv", "a\n1\n")
        self.assertEqual(list(self.ler().v), [10, 20])

    def test_so_os_anos_pedidos(self):
        for ano in (2024, 2025, 2026):
            self.gravar(f"ons/x/{ano}.csv", f"data,v\n{ano}-01-01,{ano}\n")
        self.assertEqual(list(self.ler(desde=2025).v), [2025, 2026])
        self.assertEqual(list(self.ler(desde=2025, ate=2025).v), [2025])

    def test_o_que_falta_e_erro_e_nao_tabela_vazia(self):
        self.gravar("ons/x/2026.csv", "data,v\n2026-01-01,1\n")
        with self.assertRaises(FileNotFoundError):
            self.ler("ons/outra")
        with self.assertRaises(FileNotFoundError):
            self.ler(desde=2027)

    def test_outro_fuso_e_recusado(self):
        self.gravar("ons/x/2026.csv", "instante,v\n2026-01-01T00:00+00:00,1\n")
        with self.assertRaises(ValueError):
            self.ler()

    def test_todas_as_series_publicadas_sao_lidas(self):
        for pasta in sorted((RAIZ / "series").glob("*/*")):
            with self.subTest(pasta.name):
                anos = [int(p.stem[:4]) for p in pasta.iterdir() if p.name[:4].isdigit()]
                if not anos:
                    continue  # série nova: a ficha entra com o código, e os dados depois
                ano = max(anos)
                t = leitura.ler(f"{pasta.parent.name}/{pasta.name}", desde=ano)
                self.assertGreater(len(t), 0)
                self.assertIn("qualidade", t)

    def test_a_coleta_nao_importa_o_pandas(self):
        codigo = "import pkgutil, importlib, sys, coletor\nfor m in pkgutil.iter_modules(coletor.__path__):\n    m.name == '__main__' or importlib.import_module('coletor.' + m.name)\nsys.exit('pandas' in sys.modules or 'indicadores' in sys.modules)"
        self.assertEqual(subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ).returncode, 0)


if __name__ == "__main__":
    unittest.main()
