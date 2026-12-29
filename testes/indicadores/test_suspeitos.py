"""O valor marcado como suspeito sai da conta e continua no publicado."""

import math
import unittest
from datetime import date

import pandas as pd

from coletor import qualidade
from indicadores import hidrologia, preco, suspeitos

DIAS = pd.date_range("2026-12-01", periods=15, freq="D")


def horas(coluna, valores, marcadas=()):
    """Quinze dias de 24 horas; `valores` troca (dia, hora)."""
    linhas = [{"dia": d, "hora": h, coluna: valores.get((d.day, h), 100.0 + h), "qualidade": "suspeito" if (d.day, h) in marcadas else "completo"} for d in DIAS for h in range(24)]
    return pd.DataFrame(linhas)


def diario(valores, sub="S"):
    return pd.DataFrame({sub: valores}, index=pd.date_range("2026-12-01", periods=len(valores), freq="D"), dtype=float)


def marca(tabela, *dias):
    return pd.DataFrame({c: [d.day in dias for d in tabela.index] for c in tabela}, index=tabela.index)


class Preco(unittest.TestCase):
    def cmo(self, *erros):
        return suspeitos.cmo(horas("cmo_rs_mwh", {e: 27472.44 for e in erros}, set(erros)))

    def test_hora_suspeita_vira_a_media_das_vizinhas_do_dia(self):
        publicado, das_contas = self.cmo((8, 22))
        self.assertEqual(publicado.loc["2026-12-08", 22], 27472.44)
        self.assertEqual(das_contas.loc["2026-12-08", 22], (121 + 123) / 2)
        self.assertEqual((publicado != das_contas).to_numpy().sum(), 1)

    def test_na_ponta_do_dia_e_em_horas_seguidas(self):
        self.assertEqual(self.cmo((8, 23))[1].loc["2026-12-08", 23], 122)
        self.assertEqual(list(self.cmo((8, 0), (8, 1))[1].loc["2026-12-08", [0, 1]]), [102, 102])
        self.assertEqual(list(self.cmo((8, 10), (8, 11))[1].loc["2026-12-08", [10, 11]]), [(109 + 112) / 2] * 2)

    def test_pico_sem_marca_fica(self):
        # 04/02/2026, 20h: 4.833 nos quatro submercados.
        tabela = horas("cmo_rs_mwh", {(8, 20): 4833.31})
        self.assertEqual(suspeitos.cmo(tabela)[1].loc["2026-12-08", 20], 4833.31)

    def test_dia_inteiro_suspeito_fica_vazio(self):
        das_contas = self.cmo(*[(8, h) for h in range(24)])[1]
        self.assertTrue(das_contas.loc["2026-12-08"].isna().all())


class Geracao(unittest.TestCase):
    def test_mediana_da_mesma_hora(self):
        tabela = horas("geracao_mwmed", {(8, 12): 9e4, (7, 12): 50.0}, {(8, 12)})
        limpa = preco._geracao(tabela)
        self.assertEqual(limpa.loc["2026-12-08", 12], 112)
        self.assertEqual(limpa.loc["2026-12-07", 12], 50, "o que não tem marca não muda")


class Nivel(unittest.TestCase):
    def test_tres_dias_seguidos(self):
        d = diario([39.4, 39.4, 30.3, 30.3, 30.2, 38.9, 38.8])
        limpo = suspeitos.nivel(d, marca(d, 3, 4, 5))
        self.assertEqual(limpo["S"].iloc[3], (38.9 + 39.4) / 2)
        self.assertEqual(limpo["S"].iloc[0], 39.4)

    def test_o_publicado_aparece_e_a_faixa_usa_o_trocado(self):
        linhas = []
        for ano in range(2016, 2027):
            for d in pd.date_range(f"{ano}-07-01", periods=15):
                for sub in hidrologia.SUBMERCADOS:
                    erro = ano == 2018 and d.day == 8 and sub == "NE"
                    linhas.append({"data": d, "subsistema": sub, "ear_max_mwmes": 100.0, "ear_mwmes": 5.0 if erro else 50.0, "ear_percentual": 5.0 if erro else 50.0, "qualidade": "suspeito" if erro else "completo"})
        ear = pd.DataFrame(linhas)
        percentual, capacidade = hidrologia.armazenamento(ear)
        comparavel = hidrologia.comparavel(ear, percentual, capacidade)
        self.assertEqual((percentual.loc["2018-07-08", "NE"], comparavel.loc["2018-07-08", "NE"]), (5, 50))
        self.assertEqual((percentual.loc["2018-07-08", "SIN"], comparavel.loc["2018-07-08", "SIN"]), (155 / 4, 50))
        n = hidrologia.na_data(percentual["NE"], date(2026, 7, 8), comparavel["NE"])
        self.assertEqual((n.faixa.minimo, n.faixa.amostra, n.valor), (50, 10, 50))
        self.assertEqual(hidrologia.na_data(percentual["NE"], date(2018, 7, 8), comparavel["NE"]).valor, 5)


class Afluencia(unittest.TestCase):
    def conta(self, energia, percentual):
        e, p = diario([1000.0] * 4 + [energia] + [1100.0] * 4), diario([100.0] * 4 + [percentual] + [110.0] * 4)
        limpa, mlt = suspeitos.afluencia(e, p, hidrologia.media_de_longo_termo(e, p), marca(e, 5))
        return limpa["S"].iloc[4], mlt["S"].iloc[4]

    def test_vale_a_coluna_que_combina_com_os_vizinhos(self):
        for energia, percentual, certa in ((10500.0, 105.0, 1050.0), (105.0, 105.0, 1050.0), (1050.0, 1050.0, 1050.0), (1050.0, 10.5, 1050.0), (1050.0, 0.0, 1050.0)):
            with self.subTest((energia, percentual)):
                e, mlt = self.conta(energia, percentual)
                self.assertAlmostEqual(e, certa)
                self.assertAlmostEqual(mlt, 1000)

    def test_as_duas_erradas_usam_os_vizinhos(self):
        self.assertAlmostEqual(self.conta(10500.0, 1050.0)[0], 1050)


class SemMarca(unittest.TestCase):
    def test_nada_muda(self):
        d = diario([50, math.nan, 5, 50])
        self.assertIs(suspeitos.nivel(d, marca(d)), d)
        self.assertIs(suspeitos.geracao(d, marca(d)), d)
        self.assertIs(suspeitos.preco(d, marca(d)), d)
        self.assertIs(suspeitos.afluencia(d, d, d, marca(d))[0], d)

    def test_a_palavra_e_a_da_coleta(self):
        self.assertEqual(suspeitos.SUSPEITO, qualidade.SUSPEITO)


if __name__ == "__main__":
    unittest.main()
