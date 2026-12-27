"""Casos feitos à mão para indicadores/hidrologia.py."""

import math
import unittest
from datetime import date

import pandas as pd

from indicadores import hidrologia as h


def ear(dia: str, energia: dict, capacidade: dict) -> list[dict]:
    return [{"data": pd.Timestamp(dia), "subsistema": s, "ear_mwmes": energia[s], "ear_max_mwmes": capacidade[s], "ear_percentual": 100 * energia[s] / capacidade[s]} for s in energia]


class Armazenamento(unittest.TestCase):
    capacidade = {"SE": 200.0, "S": 20.0, "NE": 50.0, "N": 30.0}

    def test_sin_pondera_pela_capacidade(self):
        p, c = h.armazenamento(pd.DataFrame(ear("2026-12-01", {"SE": 100.0, "S": 20.0, "NE": 50.0, "N": 30.0}, self.capacidade)))
        self.assertAlmostEqual(p.loc["2026-12-01", "SIN"], 100 * 200 / 300)
        self.assertEqual(c.loc["2026-12-01", "SIN"], 300)
        self.assertEqual(p.loc["2026-12-01", "SE"], 50)

    def test_sin_vazio_sem_um_submercado(self):
        p, _ = h.armazenamento(pd.DataFrame(ear("2026-12-01", {"SE": 100.0, "S": 20.0, "NE": 50.0}, self.capacidade)))
        self.assertTrue(math.isnan(p.loc["2026-12-01", "SIN"]))
        self.assertEqual(p.loc["2026-12-01", "NE"], 100)

    def test_dia_que_falta_aparece_vazio(self):
        linhas = [x for d in ("2026-12-01", "2026-12-03") for x in ear(d, {"SE": 1.0, "S": 1.0, "NE": 1.0, "N": 1.0}, self.capacidade)]
        p, _ = h.armazenamento(pd.DataFrame(linhas))
        self.assertTrue(p.loc["2026-12-02"].isna().all())


class MesmaData(unittest.TestCase):
    def serie(self, valores: dict) -> pd.Series:
        s = pd.Series(valores, dtype=float)
        s.index = pd.to_datetime(s.index)
        return s

    def test_valor_faixa_e_posicao(self):
        s = self.serie({f"{a}-12-24": v for a, v in zip(range(2016, 2027), [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 55])})
        n = h.na_data(s, date(2026, 12, 24))
        self.assertEqual((n.valor, n.anos), (55, (2016, 2025)))
        self.assertEqual((n.faixa.minimo, n.faixa.mediana, n.faixa.maximo, n.faixa.amostra), (10, 55, 100, 10))
        self.assertEqual(n.posicao, {"situacao": "dentro", "percentil": 50})

    def test_sem_valor_no_dia_a_faixa_continua(self):
        n = h.na_data(self.serie({f"{a}-12-24": 10 for a in range(2016, 2026)}), date(2026, 12, 24))
        self.assertIsNone(n.valor)
        self.assertIsNone(n.posicao)
        self.assertEqual(n.faixa.mediana, 10)

    def test_cada_dia_usa_os_dez_anos_antes_do_seu(self):
        # Em 31/12/2025 a faixa vai de 2015 a 2024; em 01/01/2026, de 2016 a 2025.
        s = self.serie({**{f"{a}-12-31": a for a in range(2010, 2026)}, **{f"{a}-01-01": a for a in range(2010, 2027)}}).sort_index()
        f = h.contra_a_faixa(s, date(2026, 1, 1), 2)
        self.assertEqual(f.iloc[0].to_dict(), {"atual": 2025, "minimo": 2015, "mediana": 2019.5, "maximo": 2024})
        self.assertEqual(f.iloc[1].to_dict(), {"atual": 2026, "minimo": 2016, "mediana": 2020.5, "maximo": 2025})


class Capacidade(unittest.TestCase):
    def serie(self, trechos: list) -> pd.Series:
        return pd.concat([pd.Series(v, index=pd.date_range(a, b, freq="D"), dtype=float) for a, b, v in trechos])

    def test_mudanca_dentro_do_periodo_comparado(self):
        s = self.serie([("2010-01-01", "2019-10-25", 199440.7), ("2019-10-26", "2026-12-24", 200339.2)])
        m = h.mudancas_de_capacidade(s, date(2026, 12, 24))
        self.assertEqual(m, [h.MudancaDeCapacidade(date(2019, 10, 26), 199440.7, 200339.2)])
        self.assertEqual(
            h.aviso_de_capacidade("SE", m),
            "A capacidade de armazenamento (SE/CO) mudou entre os anos comparados: em 26/10/2019, de 199.441 para 200.339 MWmês (+0,5%).",
        )

    def test_mudanca_antes_da_primeira_data_nao_conta(self):
        s = self.serie([("2010-01-01", "2016-12-23", 100), ("2016-12-24", "2026-12-24", 200)])
        self.assertEqual(h.mudancas_de_capacidade(s, date(2026, 12, 24)), [])
        self.assertEqual(len(h.mudancas_de_capacidade(s, date(2026, 12, 23))), 1)
        self.assertIsNone(h.aviso_de_capacidade("SE", []))

    def test_dia_vazio_nao_e_mudanca(self):
        s = self.serie([("2016-01-01", "2026-12-24", 100)])
        s.loc["2020-05-01"] = math.nan
        self.assertEqual(h.mudancas_de_capacidade(s, date(2026, 12, 24)), [])

    def test_queda_e_duas_mudancas(self):
        s = self.serie([("2016-01-01", "2018-12-31", 1000), ("2019-01-01", "2022-08-26", 1100), ("2022-08-27", "2026-12-24", 990)])
        aviso = h.aviso_de_capacidade("SIN", h.mudancas_de_capacidade(s, date(2026, 12, 24)))
        self.assertIn("em 01/01/2019, de 1.000 para 1.100 MWmês (+10,0%); em 27/08/2022, de 1.100 para 990 MWmês (-10,0%).", aviso)


class Afluencia(unittest.TestCase):
    def test_media_de_trinta_dias(self):
        s = pd.Series([0.0] + [100.0] * 15 + [200.0] * 15, index=pd.date_range("2026-01-01", periods=31, freq="D"))
        m = h.afluencia_movel(s)
        self.assertEqual(m.iloc[30], 150)
        self.assertTrue(m.iloc[:29].isna().all())

    def test_pede_quinze_dias_com_valor(self):
        s = pd.Series([1.0] * 15 + [math.nan] * 15, index=pd.date_range("2026-01-01", periods=30, freq="D"))
        self.assertEqual(h.afluencia_movel(s).iloc[29], 1)
        s.iloc[0] = math.nan
        self.assertTrue(math.isnan(h.afluencia_movel(s).iloc[29]))

    def test_no_ano(self):
        s = pd.Series(range(10), index=pd.date_range("2025-12-30", periods=10, freq="D"), dtype=float)
        self.assertEqual(h.no_ano(s, date(2026, 1, 3)).tolist(), [2, 3, 4])


if __name__ == "__main__":
    unittest.main()
