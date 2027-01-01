"""Casos feitos à mão para indicadores/preco.py."""

import math
import tempfile
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

from indicadores import hidrologia, leitura, preco

LIMITES = pd.DataFrame({"piso": {2025: 58.60, 2026: 57.31}, "teto_horario": {2025: 1542.23, 2026: 1611.04}})


def dias(inicio: str, linhas: list) -> pd.DataFrame:
    """Uma grade: cada item é um número (as 24 horas iguais), uma lista de 24 ou None (dia vazio)."""
    valores = [[math.nan] * 24 if v is None else v if isinstance(v, list) else [float(v)] * 24 for v in linhas]
    return pd.DataFrame(valores, index=pd.date_range(inicio, periods=len(linhas), freq="D"), columns=range(24), dtype=float)


class Grade(unittest.TestCase):
    def tabela(self, linhas):
        return pd.DataFrame([{"dia": pd.Timestamp(d), "hora": h, "v": v} for d, h, v in linhas])

    def test_dia_sem_uma_hora_fica_todo_vazio(self):
        linhas = [("2026-12-01", h, 1.0) for h in range(24)] + [("2026-12-02", h, 1.0) for h in range(23)]
        por_hora = leitura.grade(self.tabela(linhas), "v")
        self.assertEqual(int(por_hora.iloc[1].notna().sum()), 23)
        g = leitura.dias_completos(por_hora)
        self.assertEqual(g.notna().all(axis=1).tolist(), [True, False])
        self.assertTrue(g.iloc[1].isna().all())

    def test_dia_que_falta_na_fonte_aparece_vazio(self):
        linhas = [(d, h, 1.0) for d in ("2026-12-05", "2026-12-07") for h in range(24)]
        g = leitura.grade(self.tabela(linhas), "v")
        self.assertEqual(len(g), 3)
        self.assertTrue(g.loc["2026-12-06"].isna().all())

    def test_hora_repetida_e_erro(self):
        with self.assertRaises(ValueError):
            leitura.grade(self.tabela([("2026-12-01", 0, 1.0), ("2026-12-01", 0, 2.0)]), "v")


class Recortes(unittest.TestCase):
    def test_janela_termina_no_dia_e_mostra_o_que_falta(self):
        j = preco.janela(dias("2026-12-02", [1, 2]), date(2026, 12, 3), 3)
        self.assertEqual([str(d.date()) for d in j.index], ["2026-12-01", "2026-12-02", "2026-12-03"])
        self.assertTrue(j.iloc[0].isna().all())

    def test_o_mes_do_dia_vai_so_ate_ele(self):
        m = preco.meses(date(2026, 3, 10), 3)
        self.assertEqual([(str(x[0].date()), len(x)) for x in m], [("2026-01-01", 31), ("2026-02-01", 28), ("2026-03-01", 10)])

    def test_ultimo_dia_comum(self):
        cmo, geracao = dias("2026-12-01", [1, 1, None]), dias("2026-12-01", [1, 1, 1])
        self.assertEqual(preco.ultimo_dia_comum(cmo, geracao), date(2026, 12, 2))
        with self.assertRaises(ValueError):
            preco.ultimo_dia_comum(dias("2026-12-01", [1]), dias("2026-12-02", [1]))


class Nivel(unittest.TestCase):
    def test_media_aceita_cmo_negativo_e_pula_dia_vazio(self):
        self.assertEqual(preco.medio(dias("2026-12-01", [-10, None, 40])), 15)

    def test_media_vazia_quando_falta_mais_da_metade(self):
        self.assertEqual(preco.medio(dias("2026-12-01", [10, None])), 10)
        self.assertIsNone(preco.medio(dias("2026-12-01", [10, None, None])))

    def test_media_por_mes(self):
        m = preco.medio_por_mes(dias("2026-11-30", [100, 10, 20]), date(2026, 12, 2), 2)
        self.assertEqual(m.to_dict(), {"2026-11": 100, "2026-12": 15})

    def test_mesma_janela_um_ano_de_cada_vez(self):
        g = pd.concat([dias("2024-02-27", [1, 3]), dias("2025-02-27", [5, 7]), dias("2026-02-27", [None, 9])])
        # 28/02/2024 e 28/02/2025: as duas janelas têm os dois dias; a de 2026, só um.
        self.assertEqual(preco.mesma_janela(g, date(2026, 2, 28), 2).to_dict(), {2024: 2, 2025: 6, 2026: 9})

    def test_mesma_janela_pula_o_ano_em_que_a_serie_comeca_no_meio(self):
        g = dias("2025-12-02", [1] * 400)
        self.assertEqual(preco.mesma_janela(g, date(2026, 12, 3), 3).index.tolist(), [2026])

    def test_a_faixa_diz_so_os_anos_com_valor(self):
        r = preco._contra_outros_anos({2023: None, 2024: 0.9, 2025: 0.8, 2026: 1.0, 2027: 0.85}, date(2027, 1, 2))
        self.assertEqual((r["descricao"], r["amostra"]), ("mesma janela, 2023/24 a 2025/26", 3))
        vazia = preco._contra_outros_anos({2025: None, 2026: None, 2027: 0.85}, date(2027, 1, 2))
        self.assertEqual((vazia["descricao"], vazia["amostra"]), ("mesma janela, 2024/25 a 2025/26", None))

    def test_a_janela_que_cruza_o_ano_leva_os_dois(self):
        # A janela de 30 dias até 29/12 cabe em um ano; até 04/01, começa em 06/12; até 30/01, em 01/01.
        for dia, rotulo in ((date(2026, 12, 29), "2026"), (date(2027, 1, 4), "2026/27"), (date(2027, 1, 29), "2026/27"), (date(2027, 1, 30), "2027"), (date(2027, 1, 31), "2027")):
            self.assertEqual(preco.nome_da_janela(dia.year, dia), rotulo, dia)
        self.assertEqual(preco.nome_da_janela(2025, date(2027, 1, 4)), "2024/25")
        self.assertEqual(preco.nome_da_janela(2000, date(2027, 1, 4)), "1999/00")

    def test_a_faixa_e_as_barras_usam_o_mesmo_nome(self):
        valores = {2025: 0.8, 2026: 1.0, 2027: 0.85}
        for dia, faixa in ((date(2027, 1, 4), "mesma janela, 2024/25 a 2025/26"), (date(2027, 1, 31), "mesma janela, 2025 a 2026")):
            self.assertEqual(preco._contra_outros_anos(valores, dia)["descricao"], faixa)

    def test_faixa_central_de_cada_hora(self):
        h = preco.por_hora(dias("2026-12-01", list(range(11))))
        self.assertEqual(h.iloc[0].to_dict(), {"media": 5, "inferior": 1, "mediana": 5, "superior": 9})
        self.assertEqual(len(h), 24)
        self.assertTrue(preco.por_hora(dias("2026-12-01", [1, None, None])).isna().all().all())


class Piso(unittest.TestCase):
    def test_horas_no_piso_usa_o_piso_de_cada_ano(self):
        pld = dias("2025-12-31", [58.60, 57.31])
        self.assertEqual(preco.horas_no_piso(pld, LIMITES), 100)
        self.assertEqual(preco.horas_no_piso(dias("2025-12-31", [57.31, 58.60]), LIMITES), 0)

    def test_abaixo_do_piso_nao_conta_o_empate(self):
        cmo = dias("2026-12-01", [[57.31] * 12 + [57.30] * 6 + [-1.0] * 6])
        self.assertEqual(preco.horas_abaixo_do_piso(cmo, LIMITES), 50)

    def test_dia_vazio_nao_entra_no_total_de_horas(self):
        self.assertEqual(preco.horas_no_piso(dias("2026-12-01", [57.31, None, 100]), LIMITES), 50)

    def test_ano_sem_limite_nao_tem_valor(self):
        self.assertIsNone(preco.horas_no_piso(dias("2026-12-31", [57.31, 57.31]), LIMITES))

    def test_por_mes(self):
        m = preco.por_mes(preco.horas_no_piso, dias("2026-11-01", [57.31] * 30 + [100, 57.31]), LIMITES, date(2026, 12, 2), 2)
        self.assertEqual(m.to_dict(), {"2026-11": 100, "2026-12": 50})


class CapturaDaFonte(unittest.TestCase):
    precos = dias("2026-12-01", [[10.0] * 12 + [30.0] * 12] * 2)

    def test_pondera_pela_geracao(self):
        geracao = dias("2026-12-01", [[3.0] * 12 + [1.0] * 12] * 2)
        c = preco.captura(geracao, self.precos, 1)
        # (3 x 10 + 1 x 30) / 4 = 15, e a média simples é 20.
        self.assertEqual((c.preco, c.razao, c.geracao_mwh, c.dias), (15, 0.75, 96, 2))

    def test_geracao_constante_captura_a_media(self):
        self.assertEqual(preco.captura(dias("2026-12-01", [5, 5]), self.precos, 1).razao, 1)

    def test_hora_sem_geracao_nao_pesa_e_o_preco_dela_segue_na_media(self):
        c = preco.captura(dias("2026-12-01", [[math.nan] * 12 + [2.0] * 12] * 2), self.precos, 1)
        self.assertEqual((c.preco, c.razao), (30, 1.5))

    def test_so_os_dias_com_os_dois_dados(self):
        c = preco.captura(dias("2026-12-01", [5, None]), dias("2026-12-01", [10, 1000]), 1)
        self.assertEqual((c.preco, c.dias), (10, 1))

    def test_minimo_de_dias_e_geracao_nula(self):
        self.assertIsNone(preco.captura(dias("2026-12-01", [5, None]), self.precos, 2))
        self.assertIsNone(preco.captura(dias("2026-12-01", [0, 0]), self.precos, 1))
        self.assertIsNone(preco.captura(dias("2027-01-01", [5]), self.precos, 0))

    def test_preco_medio_zero_nao_tem_razao(self):
        self.assertIsNone(preco.captura(dias("2026-12-01", [1]), dias("2026-12-01", [0]), 1).razao)

    def test_preco_medio_negativo_nao_tem_razao(self):
        # Preço capturado e média de -10 dariam razão 1, como se a fonte capturasse a média.
        c = preco.captura(dias("2026-12-01", [1]), dias("2026-12-01", [-10]), 1)
        self.assertEqual((c.preco, c.razao), (-10, None))

    def test_janela_de_trinta_dias_vale_com_quinze(self):
        geracao = dias("2026-12-01", [1] * 30)
        com = lambda quantos: preco.captura_na_janela(geracao, dias("2026-12-01", [None] * (30 - quantos) + [10] * quantos), date(2026, 12, 30))
        self.assertEqual(com(15).dias, 15)
        self.assertIsNone(com(14))

    def test_janela_pede_metade_dos_dias(self):
        geracao, precos = dias("2026-12-01", [1, 1, 1]), dias("2026-12-01", [None, 10, 10])
        self.assertEqual(preco.captura_na_janela(geracao, precos, date(2026, 12, 3), 3).dias, 2)
        self.assertIsNone(preco.captura_na_janela(geracao, precos, date(2026, 12, 2), 3))

    def test_mes_pede_dez_dias(self):
        m = preco.captura_por_mes(dias("2026-11-01", [1] * 39), dias("2026-11-01", [20] * 39), date(2026, 12, 9), 2)
        self.assertEqual(m.loc["2026-11"].to_dict(), {"preco": 20, "razao": 1})
        self.assertTrue(m.loc["2026-12"].isna().all())

    def test_mes_com_dez_dias_exatos_tem_valor(self):
        m = preco.captura_por_mes(dias("2026-12-01", [1] * 10), dias("2026-12-01", [20] * 10), date(2026, 12, 10), 1)
        self.assertEqual(m.loc["2026-12"].to_dict(), {"preco": 20, "razao": 1})


class Variacao(unittest.TestCase):
    def test_ponta_menos_vale(self):
        v = preco.ponta_menos_vale(dias("2026-12-01", [[-5.0] + [10.0] * 22 + [40.0], None]))
        self.assertEqual(v.iloc[0], 45)
        self.assertTrue(math.isnan(v.iloc[1]))

    def test_ponta_menos_vale_vazia_se_falta_uma_hora(self):
        # A hora que falta pode ser a mais cara ou a mais barata do dia.
        self.assertTrue(math.isnan(preco.ponta_menos_vale(dias("2026-12-01", [[-5.0] + [10.0] * 22 + [math.nan]])).iloc[0]))

    def test_volatilidade_nao_usa_a_variacao_de_antes_da_janela(self):
        # O salto de 1.000 é a variação do segundo dia: entra na janela do 31º dia e sai na do 32º.
        v = preco.volatilidade(dias("2026-01-01", [0] + [1000] * 31))
        self.assertGreater(v.iloc[30], 100)
        self.assertEqual(v.iloc[31], 0)

    def test_volatilidade_e_o_desvio_das_variacoes(self):
        # Variações de +2 e -2, trinta delas: média zero, desvio amostral de 2 x raiz(30/29).
        v = preco.volatilidade(dias("2026-01-01", [0, 2] * 16))
        self.assertTrue(v.iloc[:30].isna().all())
        self.assertAlmostEqual(v.iloc[30], 2 * math.sqrt(30 / 29))

    def test_volatilidade_com_poucas_variacoes_fica_vazia(self):
        com = lambda vazios: preco.volatilidade(dias("2026-01-01", [None] * vazios + [0, 2] * 10 + [0] * (11 - vazios))).iloc[30]
        # O primeiro dia fica fora da janela; cada dia vazio seguinte tira uma variação.
        self.assertFalse(math.isnan(com(10)))
        self.assertTrue(math.isnan(com(11)))

    def test_faixa_da_volatilidade_na_mesma_data(self):
        desvio = pd.Series([1.0, 5.0, 3.0], index=pd.to_datetime(["2023-12-01", "2024-12-01", "2025-12-01"]))
        f = preco.faixa_da_volatilidade(desvio, pd.DatetimeIndex(["2026-12-01"]))
        self.assertEqual(f.iloc[0].to_dict(), {"minimo": 1, "mediana": 3, "maximo": 5})
        self.assertTrue(preco.faixa_da_volatilidade(desvio, pd.DatetimeIndex(["2026-12-02"])).isna().all().all())

    def test_descolamento_so_acima_de_um_real(self):
        se = dias("2026-12-01", [[0.0] * 24, 0, 0])
        outro = dias("2026-12-01", [[1.0] * 20 + [1.01, -3.0, 0.5, 0.0], 0, None])
        d = preco.descolamento(outro, se)
        self.assertEqual(d["horas"].iloc[:2].tolist(), [2, 0])
        self.assertAlmostEqual(d["soma"].iloc[0], 4.01)
        self.assertTrue(math.isnan(d["horas"].iloc[2]))

    def test_diferenca_de_um_real_exato_nao_e_descolamento(self):
        self.assertGreater(2.14 - 1.14, 1)
        self.assertEqual(preco.descolamento(dias("2026-12-01", [2.14]), dias("2026-12-01", [1.14]))["horas"].iloc[0], 0)

    def test_descolamento_por_mes(self):
        se, outro = dias("2026-12-01", [0, 0, 0]), dias("2026-12-01", [[2.0] * 6 + [0.0] * 18, 0, None])
        m = preco.descolamento_por_mes(outro, se, date(2026, 12, 3), 2)
        self.assertEqual(m.loc["2026-12"].to_dict(), {"horas": 6, "dias": 1, "diferenca_media": 2})
        self.assertTrue(m.loc["2026-11"].isna().all())

    def test_permanencia_vai_do_maior_ao_menor(self):
        p = preco.permanencia(dias("2026-12-01", [[float(h) for h in range(24)], None]))
        self.assertEqual((len(p), p[0], p[50], p[100]), (101, 23, 11.5, 0))


class Repositorio(unittest.TestCase):
    """Os arquivos do repositório, e não casos feitos à mão."""

    def test_pld_de_cada_ano_dentro_dos_limites(self):
        pld = leitura.ler("ccee/pld-horario", desde=preco.PLD_DESDE)
        limites = preco.limites_do_pld()
        por_ano = pld.groupby(pld["dia"].dt.year)["pld_rs_mwh"].agg(["min", "max"]).join(limites)
        self.assertFalse(por_ano["piso"].isna().any())
        self.assertTrue((por_ano["min"] >= por_ano["piso"]).all())
        self.assertTrue((por_ano["max"] <= por_ano["teto_horario"]).all())

    def test_valor_em_reais_diz_que_compara_valores_correntes(self):
        blocos = preco._indicadores(preco.carregar(), date(2026, 12, 27))
        for nome in ("pld_medio", "preco_capturado_solar", "preco_capturado_eolica"):
            self.assertEqual(blocos[nome]["referencia"]["aviso"], "Valores correntes, sem correção pela inflação", nome)
        # Percentual e razão não têm moeda.
        for nome in ("horas_no_piso", "razao_de_captura_solar", "razao_de_captura_eolica"):
            self.assertNotIn("aviso", blocos[nome]["referencia"], nome)

    def test_a_faixa_do_cmo_por_hora_conta_dias(self):
        # Em cada hora, a faixa é o quantil entre os 30 dias da janela, e não entre as horas.
        dia = date(2026, 12, 27)
        ear, _ = hidrologia.armazenamento(leitura.ler("ons/ear-diario", desde=2025))
        rotulos = {s["id"]: s["rotulo"] for s in preco._graficos(preco.carregar(), ear, dia)["cmo-por-hora"]["series"]}
        self.assertEqual((rotulos["faixa_minima"], rotulos["faixa_maxima"]), ("10% dos dias abaixo", "10% dos dias acima"))

    def test_carregar_le_as_tres_series(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            horas = [f"2026-12-01T{h:02d}:00-03:00" for h in range(24)]
            arquivos = {
                "series/ons/cmo-horario/2026.csv": ("instante,subsistema,cmo_rs_mwh", [f"{i},{s},-1.5" for i in horas for s in preco.SUBMERCADOS]),
                "series/ccee/pld-horario/2026.csv": ("instante,submercado,pld_rs_mwh", [f"{i},{s},57.31" for i in horas for s in preco.SUBMERCADOS]),
                "series/ons/geracao-horaria/2026.csv": ("instante,subsistema,fonte,geracao_mwmed", [f"{i},NE,{f},{v}" for i in horas[6:18] for f, v in (("solar", 2), ("termica", 9))]),
                "referencias/limites-pld.csv": ("ano,piso,teto_estrutural,teto_horario,ato,endereco", ["2026,57.31,785.27,1611.04,x,y"]),
            }
            for nome, (cabecalho, linhas) in arquivos.items():
                (raiz / nome).parent.mkdir(parents=True, exist_ok=True)
                (raiz / nome).write_text("\n".join(["# comentário", cabecalho, *linhas]) + "\n", encoding="utf-8")
            s = preco.carregar(raiz)
        self.assertEqual(preco.medio(s.cmo["N"]), -1.5)
        self.assertEqual(preco.horas_no_piso(s.pld["SE"], s.limites), 100)
        self.assertEqual(list(s.geracao), [("solar", "NE")])
        self.assertEqual(preco.captura(s.geracao["solar", "NE"], s.pld["NE"], 1).geracao_mwh, 24)


if __name__ == "__main__":
    unittest.main()
