"""As regras que comparam o dia com os vizinhos: o que marcam e, sobretudo, o que não marcam."""

import unittest
from datetime import date, datetime, timedelta

from coletor import coerencia as k

INICIO = date(2026, 7, 1)


def ear(valores, sub="NE"):
    return [{"data": INICIO + timedelta(days=i), "subsistema": sub, "ear_percentual": v} for i, v in enumerate(valores)]


def ena(pares, sub="S"):
    return [{"data": INICIO + timedelta(days=i), "subsistema": sub, "ena_bruta_mwmed": e, "ena_bruta_percentual_mlt": p} for i, (e, p) in enumerate(pares)]


def solar(picos, sub="NE", fonte="solar"):
    return [{"instante": datetime(2026, 7, 1, h) + timedelta(days=i), "subsistema": sub, "fonte": fonte, "geracao_mwmed": p * (h == 12) + 1.0} for i, p in enumerate(picos) for h in (0, 12)]


def dias(achados):
    return [x.dia.day for x in achados]


class Reservatorio(unittest.TestCase):
    def test_salta_e_volta(self):
        achados = k.reservatorio(ear([39.4, 39.4, 39.4, 41.7, 30.3, 30.3, 30.2, 38.9, 38.9, 38.8]))
        self.assertEqual(dias(achados), [5, 6, 7])
        self.assertEqual({x.grandeza for x in achados}, {"ear NE"})

    def test_cheia_que_fica_nao_e_erro(self):
        # S em 06/2025: o nível sobe 6,9 pontos num dia e continua subindo.
        self.assertEqual(k.reservatorio(ear([50, 51, 52, 58.9, 63, 66, 68, 69, 70])), [])

    def test_pico_de_ate_cinco_pontos_nao_e_erro(self):
        self.assertEqual(k.reservatorio(ear([50] * 7 + [55] + [50] * 7)), [])
        self.assertEqual(dias(k.reservatorio(ear([50] * 7 + [55.1] + [50] * 7))), [8])

    def test_na_ponta_da_serie_nao_ha_juizo(self):
        self.assertEqual(k.reservatorio(ear([50] * 7 + [5])), [])
        self.assertEqual(k.reservatorio(ear([5] + [50] * 7)), [])

    def test_dia_vazio_nao_e_vizinho(self):
        self.assertEqual(dias(k.reservatorio(ear([50, None, 5, None, 50]))), [3])


class Afluencia(unittest.TestCase):
    bom = [(1000.0, 100.0)] * 4

    def motivos(self, meio, depois=None):
        return [(x.dia.day, x.motivo) for x in k.afluencia(ena(self.bom + [meio] + (self.bom if depois is None else depois)))]

    def test_uma_coluna_errada(self):
        for meio in ((10000.0, 100.0), (100.0, 100.0), (1000.0, 1000.0), (1000.0, 10.0), (1000.0, 0.0)):
            with self.subTest(meio):
                self.assertEqual(self.motivos(meio), [(5, k.NAO_CONFEREM)])

    def test_uma_coluna_errada_no_ultimo_dia(self):
        self.assertEqual(self.motivos((1000.0, 10.0), []), [(5, k.NAO_CONFEREM)])

    def test_as_duas_colunas_erradas(self):
        self.assertEqual(self.motivos((10000.0, 1000.0)), [(5, k.FORA_DO_NIVEL)])
        self.assertEqual(self.motivos((100.0, 10.0)), [(5, k.FORA_DO_NIVEL)])

    def test_cheia_no_ultimo_dia_nao_e_erro(self):
        # No Sul, a energia já subiu 7,7 vezes em poucos dias.
        self.assertEqual(self.motivos((7700.0, 770.0), []), [])

    def test_virada_do_mes_nao_e_erro(self):
        # A MLT muda em degrau, com um dia de transição (SE/CO), e chega a dobrar (N).
        self.assertEqual(k.afluencia(ena([(1000, 100.0)] * 4 + [(1000, 100 / 1.4)] + [(1000, 50.0)] * 4)), [])


class Geracao(unittest.TestCase):
    def test_so_a_hora_errada(self):
        achados = k.geracao(solar([600] * 7 + [6000] + [600] * 7))
        self.assertEqual([(x.tempo, x.valor, x.referencia) for x in achados], [(datetime(2026, 7, 8, 12), 6001.0, 601.0)])

    def test_parque_novo_nao_e_erro(self):
        self.assertEqual(k.geracao(solar([600] * 7 + [2500] * 7)), [])
        self.assertEqual(k.geracao(solar([600] * 7 + [6000])), [], "sem o dia seguinte, não há juízo")

    def test_conjunto_pequeno_e_outras_fontes_ficam_de_fora(self):
        self.assertEqual(k.geracao(solar([4] * 7 + [80] + [4] * 7, sub="N")), [])
        self.assertEqual(k.geracao(solar([600] * 7 + [6000] + [600] * 7, fonte="termica")), [])


if __name__ == "__main__":
    unittest.main()
