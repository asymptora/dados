"""Coletor do PLD da CCEE: lê os links da página pública, espera 10 s entre
pedidos, converte o CSV da fonte e só regrava o que mudou."""

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from coletor import ccee

PAGINA = """
<li class="resource-item" data-id="a"><a class="heading" href="/dataset/pld_horario/resource/a" title="pld_horario_2026 ">x</a>
<a class="btn" href="https://pda-download.ccee.org.br/AAA/content">Baixar</a></li>
<li class="resource-item" data-id="b"><a class="heading" href="/dataset/pld_horario/resource/b" title="pld_historico_semanal_2001_2020 ">x</a>
<a class="btn" href="https://pda-download.ccee.org.br/BBB/content">Baixar</a></li>
"""
CSV = (
    '"MES_REFERENCIA";"SUBMERCADO";"PERIODO_COMERCIALIZACAO";"DIA";"HORA";"PLD_HORA"\r\n'
    '"202612";SUDESTE;1;"20";"01";57.31\r\n'
    '"202612";NORTE;1;"20";"00";61.5\r\n'
    '"202612";SUDESTE;1;"20";"00";57.31\r\n'
).encode("iso-8859-2")


class Ccee(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)
        self.pedidos, self.esperas = [], []

    def tearDown(self):
        self._tmp.cleanup()

    def obter(self, url):
        self.pedidos.append(url)
        return PAGINA.encode() if url == ccee.PAGINA else CSV

    def coletar(self):
        return ccee.coletar(self.raiz, datetime(2026, 12, 20, 16, 7, tzinfo=timezone.utc), obter=self.obter, esperar=self.esperas.append)

    def test_links_da_pagina(self):
        self.assertEqual(ccee.arquivos(PAGINA), {2026: "https://pda-download.ccee.org.br/AAA/content"})

    def test_coleta_e_formato(self):
        resumo = self.coletar()
        self.assertTrue(resumo["mudou"])
        self.assertEqual(resumo["cobre_ate"], "2026-12-20")
        self.assertEqual(self.esperas, [10.0])
        texto = (self.raiz / "series/ccee/pld-horario/2026.csv").read_text(encoding="utf-8")
        self.assertIn("CC BY 4.0", texto)
        dados = [l for l in texto.splitlines() if not l.startswith("#")]
        self.assertEqual(dados, ["instante,submercado,pld_rs_mwh", "2026-12-20T00:00-03:00,N,61.50", "2026-12-20T00:00-03:00,SE,57.31", "2026-12-20T01:00-03:00,SE,57.31"])

    def test_sem_mudanca_sem_regravar(self):
        self.coletar()
        self.assertFalse(self.coletar()["mudou"])

    def test_nunca_usa_a_api(self):
        self.coletar()
        self.assertFalse(any("/api/" in u for u in self.pedidos))


if __name__ == "__main__":
    unittest.main()
