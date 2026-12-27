"""A montagem dos arquivos de página, contra esquemas/."""

import contextlib
import io
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from indicadores import leitura, montar, pagina, preco
from testes.test_esquemas import ESQUEMAS, desencontros, erros


class Piso(unittest.TestCase):
    limites = pd.DataFrame({"piso": {2025: 58.60, 2026: 57.31}})

    def test_um_ano(self):
        self.assertEqual(preco.linhas_do_piso(self.limites, date(2026, 1, 30)), [{"id": "piso", "rotulo": "piso do PLD", "valor": 57.31}])

    def test_virada_do_ano_traz_os_dois(self):
        linhas = preco.linhas_do_piso(self.limites, date(2026, 1, 29))
        self.assertEqual([(l["id"], l["rotulo"], l["valor"]) for l in linhas], [("piso", "piso do PLD em 2026", 57.31), ("piso_2025", "piso do PLD em 2025", 58.60)])

    def test_ano_sem_limite_nao_herda_o_anterior(self):
        self.assertEqual([l["id"] for l in preco.linhas_do_piso(self.limites, date(2027, 1, 5))], ["piso_2026"])
        self.assertEqual(preco.linhas_do_piso(self.limites, date(2027, 3, 5)), [])


class Paineis(unittest.TestCase):
    """Com as séries do repositório: o formato, e não os valores, que a fonte revisa."""

    def test_arquivos_dentro_do_formato(self):
        real = pagina.contexto(leitura.RAIZ, "abcdef1", "2026-12-26T22:30:00-03:00")
        # Hoje; a virada do ano, com dois pisos; e 29/02, com anos sem esse dia.
        for dia in (None, date(2026, 1, 10), date(2024, 2, 29)):
            c = pagina.Contexto(real.raiz, real.commit, real.gerado_em, real.conjuntos, real.verificacao, dia)
            for nome, funcao in montar.PAGINAS.items():
                with self.subTest(nome, dia=dia):
                    o = funcao(c)
                    self.assertEqual(erros(ESQUEMAS[nome], o), [])
                    self.assertEqual(desencontros(o), [])

    def test_uma_falha_nao_derruba_as_outras(self):
        def quebra(_):
            raise RuntimeError("série com problema")

        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stderr(io.StringIO()) as saida, contextlib.redirect_stdout(io.StringIO()):
            destino = Path(pasta)
            (destino / "ruim.json").write_text("anterior", encoding="utf-8")
            falhas = montar.montar(destino, commit="abcdef1", agora=datetime(2026, 12, 27, 1, 30, tzinfo=timezone.utc), paginas={"ruim": quebra, "boa": lambda c: {"gerado_em": c.gerado_em}})
            self.assertEqual(falhas, ["ruim"])
            self.assertEqual((destino / "ruim.json").read_text(encoding="utf-8"), "anterior")
            self.assertEqual(json.loads((destino / "boa.json").read_text(encoding="utf-8")), {"gerado_em": "2026-12-26T22:30:00-03:00"})
            self.assertEqual(sorted(p.name for p in destino.iterdir()), ["boa.json", "ruim.json"])
        self.assertIn("série com problema", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
