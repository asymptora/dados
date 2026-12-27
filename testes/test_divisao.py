"""Divisão dos CSV anuais em mensais, e a conferência entre os dois."""

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from coletor import ccee, divisao, saida
from coletor import series as s

ANUAL_EAR = "# x\ndata,subsistema,ear_max_mwmes,ear_mwmes,ear_percentual\n" + "".join(
    f"{date(2026, 1, 1) + timedelta(days=k)},{sub},100.000,50.000,{50 + k % 7}.0000\n" for k in range(80) for sub in ("N", "NE", "S", "SE")
)
ANUAL_PLD = "# x\ninstante,submercado,pld_rs_mwh\n2026-01-31T23:00-03:00,N,57.31\n2026-02-01T00:00-03:00,N,60.00\n"


class Divisao(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        for pasta, texto in ((s.EAR_DIARIO.pasta, ANUAL_EAR), (str(ccee.PASTA), ANUAL_PLD)):
            (self.raiz / pasta).mkdir(parents=True)
            (self.raiz / pasta / "2026.csv").write_text(texto, encoding="utf-8")

    def test_divide_e_confere(self):
        self.assertEqual(divisao.dividir(self.raiz), 3 + 2)
        self.assertEqual(divisao.conferir(self.raiz), (320 + 2, []))
        self.assertEqual({l["qualidade"] for l in saida.ler(self.raiz, s.EAR_DIARIO, 2026)}, {"completo"})

    def test_conferencia_acha_valor_linha_e_mes_errados(self):
        divisao.dividir(self.raiz)
        fevereiro = saida.caminho(self.raiz, s.EAR_DIARIO, 2026, 2)
        certo = fevereiro.read_text(encoding="utf-8")
        for errado in (certo.replace("50.000", "50.001", 1), certo.rstrip("\n").rsplit("\n", 1)[0] + "\n"):
            fevereiro.write_text(errado, encoding="utf-8")
            self.assertEqual(len(divisao.conferir(self.raiz)[1]), 1)
        fevereiro.unlink()
        self.assertTrue(divisao.conferir(self.raiz)[1])


if __name__ == "__main__":
    unittest.main()
