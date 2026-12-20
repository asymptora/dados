"""Verificação do portal da ANEEL: o estado só muda quando o portal cai ou
volta, e 48 horas fora do ar pedem a issue automática."""

import json
import tempfile
import unittest
import urllib.error
from unittest import mock
from datetime import datetime, timedelta, timezone
from pathlib import Path

from coletor import aneel


def no_ar(url: str) -> bytes:
    assert "/api/" not in url, "o robots.txt do portal proíbe /api/"
    return b'<a href="https://dadosabertos.aneel.gov.br/dataset/x/resource/a/download/a.csv"> <a href="https://dadosabertos.aneel.gov.br/dataset/x/resource/b/download/b.csv">'


def fora(url: str) -> bytes:
    raise urllib.error.URLError("[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol")


class Aneel(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)
        self.t0 = datetime(2026, 12, 20, 16, 7, tzinfo=timezone.utc)
        espera = mock.patch.object(aneel, "INTERVALO", 0)
        espera.start()
        self.addCleanup(espera.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def estado(self):
        return json.loads((self.raiz / "estado" / "aneel.json").read_text(encoding="utf-8"))

    def test_no_ar_grava_uma_vez(self):
        primeira = aneel.verificar(self.raiz, self.t0, no_ar)
        self.assertTrue(primeira["no_ar"] and primeira["mudou"])
        self.assertEqual(self.estado()["conjuntos"][aneel.CONJUNTOS[0]]["recursos"], 2)
        segunda = aneel.verificar(self.raiz, self.t0 + timedelta(hours=9), no_ar)
        self.assertFalse(segunda["mudou"], "sem mudança de situação, nada é gravado")

    def test_fora_do_ar_conta_desde_a_primeira_falha(self):
        aneel.verificar(self.raiz, self.t0, no_ar)
        caiu = aneel.verificar(self.raiz, self.t0 + timedelta(hours=1), fora)
        self.assertTrue(caiu["mudou"])
        self.assertFalse(caiu["no_ar"])
        self.assertIn("SSL", caiu["erro"])
        self.assertEqual(self.estado()["falhando_desde"], "2026-12-20T14:07:00-03:00")
        # As janelas seguintes não gravam e contam a partir da primeira falha.
        depois = aneel.verificar(self.raiz, self.t0 + timedelta(hours=40), fora)
        self.assertFalse(depois["mudou"])
        self.assertEqual(depois["horas_fora"], 39.0)
        self.assertFalse(depois["avisar"])
        limite = aneel.verificar(self.raiz, self.t0 + timedelta(hours=49), fora)
        self.assertTrue(limite["avisar"], "48 horas fora do ar pedem a issue")

    def test_volta_limpa_a_falha(self):
        aneel.verificar(self.raiz, self.t0, fora)
        voltou = aneel.verificar(self.raiz, self.t0 + timedelta(hours=50), no_ar)
        self.assertTrue(voltou["mudou"] and voltou["no_ar"])
        self.assertFalse(voltou["avisar"])
        self.assertIsNone(self.estado()["falhando_desde"])
        self.assertIsNone(self.estado()["erro"])

    def test_pagina_sem_links_e_falha(self):
        resumo = aneel.verificar(self.raiz, self.t0, lambda url: b"<html>manutencao</html>")
        self.assertFalse(resumo["no_ar"])
        self.assertIn("sem nenhum link", resumo["erro"])

    def test_um_conjunto_fora_basta(self):
        def metade(url: str) -> bytes:
            return fora(url) if aneel.CONJUNTOS[1] in url else no_ar(url)

        resumo = aneel.verificar(self.raiz, self.t0, metade)
        self.assertFalse(resumo["no_ar"])
        self.assertTrue(resumo["erro"].startswith(aneel.CONJUNTOS[1]))


if __name__ == "__main__":
    unittest.main()
