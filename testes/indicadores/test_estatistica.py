"""As contas comuns, contra casos feitos à mão."""

import math
import unittest
from datetime import date

import pandas as pd

from indicadores import estatistica as e


def serie(inicio: str, valores: list) -> pd.Series:
    return pd.Series(valores, index=pd.date_range(inicio, periods=len(valores)), dtype=float)


class Resumos(unittest.TestCase):
    def test_mediana_de_amostra_impar_e_par(self):
        self.assertEqual(e.mediana([9, 1, 5]), 5)
        self.assertEqual(e.mediana([10, 1, 4, 6]), 5)
        # o caso da home atual, que pegava o 6º de 10 valores
        self.assertEqual(e.mediana(range(1, 11)), 5.5)

    def test_valor_vazio_sai_da_conta(self):
        for vazio in (None, math.nan, pd.NA):
            with self.subTest(repr(vazio)):
                self.assertEqual(e.mediana([1, vazio, 3]), 2)
                self.assertEqual(e.media([1, vazio, 3]), 2)

    def test_amostra_vazia_nao_vira_zero(self):
        for conta in (e.media, e.mediana, e.faixa, lambda v: e.quantil(v, 0.9), lambda v: e.percentil(1, v), lambda v: e.posicao(1, v)):
            self.assertIsNone(conta([]))
            self.assertIsNone(conta([None, math.nan]))

    def test_quantil_interpola(self):
        self.assertEqual(e.quantil([0, 10, 20, 30], 0.5), 15)
        self.assertAlmostEqual(e.quantil([0, 10, 20, 30], 0.1), 3)
        self.assertEqual((e.quantil([3, 1, 2], 0), e.quantil([3, 1, 2], 1)), (1, 3))
        with self.assertRaises(ValueError):
            e.quantil([1], 90)

    def test_infinito_e_recusado(self):
        with self.assertRaises(ValueError):
            e.media([1, math.inf])


class Posicao(unittest.TestCase):
    def test_percentil_e_a_parcela_menor(self):
        self.assertEqual(e.percentil(3, [1, 2, 3, 4]), 50)
        self.assertAlmostEqual(e.percentil(3, [1, 2, None, 4]), 200 / 3)
        self.assertEqual((e.percentil(0, [1, 2]), e.percentil(9, [1, 2])), (0, 100))
        self.assertIsNone(e.percentil(None, [1, 2]))

    def test_faixa_pede_metade_dos_valores(self):
        self.assertEqual(e.faixa([4, 1, None, None]), e.Faixa(1, 2.5, 4, 2))
        self.assertIsNone(e.faixa([4, None, None]))

    def test_o_limite_da_faixa_e_dentro(self):
        amostra = [10, 20, 30, 40]
        self.assertEqual(e.posicao(40, amostra), {"situacao": "dentro", "percentil": 75})
        self.assertEqual(e.posicao(10, amostra), {"situacao": "dentro", "percentil": 0})
        self.assertEqual(e.posicao(40.1, amostra), {"situacao": "acima", "percentil": 100})
        self.assertEqual(e.posicao(9.9, amostra), {"situacao": "abaixo", "percentil": 0})
        self.assertIsNone(e.posicao(math.nan, amostra))


class Datas(unittest.TestCase):
    def test_29_de_fevereiro(self):
        self.assertEqual(e.mesma_data(date(2024, 2, 29), 2023), date(2023, 2, 28))
        self.assertEqual(e.mesma_data(date(2024, 2, 29), 2020), date(2020, 2, 29))
        self.assertEqual(e.mesma_data(date(2023, 2, 28), 2024), date(2024, 2, 28))
        self.assertEqual(e.mesma_data(date(2024, 2, 29), 1900), date(1900, 2, 28), "1900 não é bissexto")

    def test_mesma_data_nos_anos_anteriores(self):
        s = pd.Series({pd.Timestamp("2023-02-28"): 23.0, pd.Timestamp("2022-02-28"): math.nan, pd.Timestamp("2024-02-29"): 24.0})
        self.assertEqual(e.na_mesma_data(s, date(2024, 2, 29), 3), [None, None, 23.0])


class Janela(unittest.TestCase):
    def test_media_da_janela(self):
        m = e.janela_movel(serie("2026-01-01", [1, 2, 3, 4]), 3, 3)
        self.assertTrue(m.iloc[:2].isna().all())
        self.assertEqual(list(m.iloc[2:]), [2, 3])

    def test_dia_que_falta_conta_no_tamanho_e_nao_na_media(self):
        s = serie("2026-01-01", [1, 2, 3, 4, 5]).drop(pd.Timestamp("2026-01-03"))
        m = e.janela_movel(s, 3, 2)
        self.assertEqual(len(m), 5, "o dia que falta volta para o calendário")
        self.assertEqual(list(m.iloc[2:]), [1.5, 3, 4.5])
        self.assertTrue(e.janela_movel(s, 3, 3).iloc[2:].isna().all())

    def test_passa_pela_virada_do_ano(self):
        self.assertEqual(e.janela_movel(serie("2026-12-30", [3, 6, 9]), 3, 3)[pd.Timestamp("2027-01-01")], 6)

    def test_serie_vazia_e_minimo_impossivel(self):
        self.assertTrue(e.janela_movel(serie("2026-01-01", []), 3, 1).empty)
        with self.assertRaises(ValueError):
            e.janela_movel(serie("2026-01-01", [1]), 3, 4)


class Intervalo(unittest.TestCase):
    def test_valores_iguais_dao_intervalo_sem_largura(self):
        self.assertEqual(e.intervalo_da_media(serie("2026-01-01", [5] * 28), 4, semente=1), (5, 5))

    def test_a_mesma_semente_da_o_mesmo_intervalo(self):
        s = serie("2026-01-01", list(range(28)))
        a = e.intervalo_da_media(s, 4, semente=1)
        self.assertEqual(a, e.intervalo_da_media(s, 4, semente=1))
        self.assertTrue(3 <= a[0] < s.mean() < a[1] <= 24, "entre a média da menor e da maior semana")

    def test_sorteia_a_semana_inteira(self):
        # Todas as semanas são iguais: a variação dentro delas não alarga o intervalo.
        self.assertEqual(e.intervalo_da_media(serie("2026-01-01", [0, 0, 0, 0, 0, 0, 7] * 4), 4, semente=1), (1, 1))

    def test_semana_sem_dado_fica_de_fora(self):
        self.assertEqual(e.intervalo_da_media(serie("2026-01-01", [2] * 7 + [None] * 7), 2, semente=1), (2, 2))
        self.assertIsNone(e.intervalo_da_media(serie("2026-01-01", [None] * 7), 1, semente=1))

    def test_a_janela_precisa_estar_inteira(self):
        with self.assertRaises(ValueError):
            e.intervalo_da_media(serie("2026-01-01", [1] * 13), 2, semente=1)
        with self.assertRaises(ValueError):
            e.intervalo_da_media(serie("2026-01-01", [1] * 15).drop(pd.Timestamp("2026-01-05")), 2, semente=1)


if __name__ == "__main__":
    unittest.main()
