"""A carga líquida sem uma parcela."""

import unittest
from datetime import date, datetime

from coletor import agregacao as ag
from coletor import conferencia
from coletor.fontes import SUBSISTEMAS

DIAS = [date(2026, 12, d) for d in range(1, 16)]
ALVO = date(2026, 12, 8)


def horas(dia, n=24):
    return [datetime(dia.year, dia.month, dia.day, h) for h in range(n)]


def geracao(sem=(), mmgd=5000.0, horas_mmgd=24):
    """Quinze dias; no ALVO faltam os pares de `sem`, ou muda a MMGD."""
    linhas = []
    for dia in DIAS:
        for sub in SUBSISTEMAS:
            for fonte, valor in (("eolica", 900.0), ("solar", 600.0), ("mmgd", 5000.0)):
                if dia == ALVO and (fonte, sub) in sem:
                    continue
                mudou = dia == ALVO and fonte == "mmgd"
                linhas += [
                    {"instante": i, "subsistema": sub, "fonte": fonte, "geracao_mwmed": mmgd if mudou else valor}
                    for i in horas(dia, horas_mmgd if mudou else 24)
                ]
    return linhas


def carga():
    return [{"instante": i, "subsistema": sub, "carga_mwmed": 20000.0} for dia in DIAS for sub in SUBSISTEMAS for i in horas(dia)]


def liquida(linhas):
    faltas = conferencia.faltas_da_geracao(linhas, ag.PARCELAS)
    return {(l["instante"], l["subsistema"]): l for l in ag.carga_liquida(carga(), linhas, faltas)}


class CargaLiquida(unittest.TestCase):
    def test_dias_completos_nao_mudam(self):
        linhas = liquida(geracao())
        self.assertEqual({l["carga_liquida_mwmed"] for (_, sub), l in linhas.items() if sub != "SIN"}, {13500.0})
        self.assertEqual({l["carga_liquida_mwmed"] for (_, sub), l in linhas.items() if sub == "SIN"}, {4 * 13500.0})

    def test_parcela_ausente_num_subsistema_esvazia_ele_e_o_sin(self):
        linhas = liquida(geracao(sem=[("solar", "S")]))
        meio_dia = datetime(2026, 12, 8, 12)
        self.assertIsNone(linhas[meio_dia, "S"]["solar_mwmed"], "sem dado não é zero")
        for sub in ("S", "SIN"):
            self.assertIsNone(linhas[meio_dia, sub]["carga_liquida_mwmed"])
            self.assertIsNone(linhas[meio_dia, sub]["rampa_mw_h"])
        self.assertEqual(linhas[meio_dia, "NE"]["carga_liquida_mwmed"], 13500.0)
        self.assertEqual(linhas[meio_dia, "S"]["carga_mwmed"], 20000.0, "a carga continua publicada")
        # A primeira rampa do dia seguinte depende da última hora do dia vazio.
        self.assertIsNone(linhas[datetime(2026, 12, 9, 0), "S"]["rampa_mw_h"])
        self.assertEqual(linhas[datetime(2026, 12, 9, 1), "S"]["rampa_mw_h"], 0.0)

    def test_parcela_muito_baixa_esvazia_e_mantem_o_valor_da_fonte(self):
        # 09/11/2024: a MMGD veio com 1% do normal.
        linha = liquida(geracao(mmgd=50.0))[datetime(2026, 12, 8, 12), "SE"]
        self.assertEqual((linha["mmgd_mwmed"], linha["carga_liquida_mwmed"]), (50.0, None))

    def test_horas_que_faltam_esvaziam_so_elas(self):
        linhas = liquida(geracao(horas_mmgd=20))
        self.assertEqual(linhas[datetime(2026, 12, 8, 19), "SE"]["carga_liquida_mwmed"], 13500.0)
        self.assertIsNone(linhas[datetime(2026, 12, 8, 20), "SE"]["carga_liquida_mwmed"])

    def test_subsistema_que_nunca_teve_a_fonte_conta_zero(self):
        linhas = [l for l in geracao() if (l["fonte"], l["subsistema"]) != ("solar", "N")]
        self.assertEqual(liquida(linhas)[datetime(2026, 12, 8, 12), "N"]["carga_liquida_mwmed"], 14100.0)


if __name__ == "__main__":
    unittest.main()
