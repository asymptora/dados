"""Casos feitos à mão para indicadores/operacao.py."""

import json
import math
import tempfile
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

from indicadores import operacao


def dias(inicio: str, linhas: list) -> pd.DataFrame:
    """Uma grade: cada item é um número (as 24 horas iguais), uma lista de 24 ou None (dia vazio)."""
    valores = [[math.nan] * 24 if v is None else v if isinstance(v, list) else [float(v)] * 24 for v in linhas]
    return pd.DataFrame(valores, index=pd.date_range(inicio, periods=len(linhas), freq="D"), columns=range(24), dtype=float)


CORTES = ["dia", "hora", "subsistema", "fonte", "razao", operacao.CORTE]
USINAS = ["data", "uf", "fonte", operacao.CORTE]
APURADA = ["dia", "hora", "subsistema", "fonte", "geracao_verificada_mwh"]
FLUXOS = ["dia", "origem", "destino", "verificado_mwmed", "programado_mwmed"]
FALTAS = ["data", "conjunto", "grandeza", "situacao", "resolvido_em"]


def tabela(colunas: list[str], linhas: list) -> pd.DataFrame:
    t = pd.DataFrame(linhas, columns=colunas)
    t[colunas[0]] = pd.to_datetime(t[colunas[0]])
    return t


def apurados(cortes: pd.DataFrame, faltas: list, eolica: str = "2026-12-13", solar: str = "2026-12-13") -> dict:
    ate = {"eolica": pd.Timestamp(eolica), "solar": pd.Timestamp(solar)}
    return operacao.dias_apurados(cortes, tabela(FALTAS, faltas), ate)


def series(**partes) -> operacao.Series:
    vazia = dias("2026-12-01", [1])
    cortes = partes.pop("cortes", tabela(CORTES, []))
    todas = {
        "carga": partes.get("liquida", vazia),
        "liquida": vazia,
        "liquida_das_contas": partes.get("liquida", vazia),
        "geracao": {},
        "incompletos": frozenset(),
        "cortes": cortes,
        "usinas": tabela(USINAS, []),
        "apurada": tabela(APURADA, []),
        "apurados": apurados(cortes, []),
        "intercambio": tabela(FLUXOS, []),
        "cmo": {},
    }
    return operacao.Series(**(todas | partes))


class Leitura(unittest.TestCase):
    def test_hora_que_falta_fica_vazia_e_dia_que_falta_aparece(self):
        t = pd.DataFrame([{"dia": pd.Timestamp(d), "hora": h, "v": 1} for d, h in (("2026-12-01", 0), ("2026-12-03", 5))])
        g = operacao.grade(t, "v")
        self.assertEqual(g.shape, (3, 24))
        self.assertEqual(int(g.notna().sum().sum()), 2)

    def test_so_a_falta_que_a_fonte_nao_corrigiu_conta(self):
        with tempfile.TemporaryDirectory() as pasta:
            (Path(pasta) / "qualidade").mkdir()
            (Path(pasta) / "qualidade" / "2026.csv").write_text(
                "# nota\ndata,conjunto,grandeza,situacao,motivo,valor,referencia,detectado_em,resolvido_em\n"
                "2026-12-01,curva-carga,carga N,ausente,sem dados,,,x,\n"
                "2026-12-02,geracao-usina-2,geracao termica,parcial,valor baixo,,,x,\n"
                "2026-12-03,geracao-usina-2,geracao solar NE,suspeito,valor negativo,,,x,\n"
                "2026-12-04,curva-carga,carga N,ausente,sem dados,,,x,2026-12-05T13:07:00-03:00\n",
                encoding="utf-8",
            )
            self.assertEqual([d.day for d in operacao.faltas(Path(pasta)).data], [1, 2])
            with self.assertRaises(FileNotFoundError):
                operacao.faltas(Path(pasta), desde=2027)


class DiaCompleto(unittest.TestCase):
    def setUp(self):
        self.s = series(
            liquida=dias("2026-12-20", [10, 20, [math.nan] + [30] * 23, 40]),
            carga=dias("2026-12-20", [10, 20, 30, 40]),
            incompletos=frozenset([pd.Timestamp("2026-12-23")]),
        )

    def test_falta_de_hora_ou_marca_da_fonte_deixam_o_dia_incompleto(self):
        self.assertEqual([operacao.completo(self.s, date(2026, 12, d)) for d in range(19, 25)], [False, True, True, False, False, False])

    def test_procura_o_ultimo_dia_completo_e_diz_o_que_pulou(self):
        self.assertEqual(operacao.ultimo_dia_completo(self.s, date(2026, 12, 23)), (date(2026, 12, 21), [date(2026, 12, 23), date(2026, 12, 22)]))
        self.assertIsNone(operacao.ultimo_dia_completo(self.s, date(2026, 12, 23), procura=1))

    def test_dia_incompleto_fica_vazio_e_nao_zero(self):
        m = operacao.media_por_dia(self.s, date(2026, 12, 23), 4)
        self.assertEqual(m.carga.dropna().tolist(), [10, 20])
        self.assertEqual(m.carga_liquida.isna().tolist(), [False, False, True, True])
        self.assertTrue(operacao.carga_liquida_dos_ultimos_dias(self.s, date(2026, 12, 23), 2).isna().all().all())
        self.assertIsNone(operacao.menor_carga_liquida(self.s, date(2026, 12, 23)))
        self.assertIsNone(operacao.maior_rampa(self.s, date(2026, 12, 22)))


class Rampa(unittest.TestCase):
    def test_a_primeira_hora_usa_o_dia_anterior(self):
        r = operacao.rampas(dias("2026-12-01", [10, 25]))
        self.assertTrue(math.isnan(r.iloc[0, 0]))
        self.assertEqual(r.iloc[1].tolist(), [15] + [0] * 23)

    def test_maior_subida_e_a_hora_em_que_termina(self):
        s = series(liquida=dias("2026-12-01", [0, [0] * 15 + [5, 12, 20, 21] + [21] * 5]))
        self.assertEqual(operacao.maior_rampa(s, date(2026, 12, 2)), operacao.NaHora(8, 17))
        self.assertEqual(operacao.maior_rampa(s, date(2026, 12, 2), horas=3), operacao.NaHora(20, 17))

    def test_a_maior_subida_pode_ser_na_virada_do_dia(self):
        s = series(liquida=dias("2026-12-01", [10, [40] + [41] * 23]))
        self.assertEqual(operacao.maior_rampa(s, date(2026, 12, 2)), operacao.NaHora(30, 0))

    def test_sem_o_dia_anterior_as_primeiras_horas_nao_entram(self):
        s = series(liquida=dias("2026-12-01", [None, [0, 50, 90] + [91] * 21]))
        self.assertEqual(operacao.maior_rampa(s, date(2026, 12, 2)), operacao.NaHora(50, 1))
        self.assertEqual(operacao.maior_rampa(s, date(2026, 12, 2), horas=3), operacao.NaHora(91, 3))

    def test_menor_carga_liquida_na_primeira_hora_do_empate(self):
        s = series(liquida=dias("2026-12-01", [[9] * 10 + [3, 3] + [9] * 12]))
        self.assertEqual(operacao.menor_carga_liquida(s, date(2026, 12, 1)), operacao.NaHora(3, 10))


class DiasIguais(unittest.TestCase):
    """Quinze quartas-feiras, com o dia anterior de cada uma, terminando em 23/12/2026."""

    def setUp(self):
        linhas = [0] * 99
        for i in range(15):
            linhas[98 - 7 * i] = [0] * 15 + [100 + i] * 9
        self.dia = date(2026, 12, 23)
        self.liquida = dias("2026-09-16", linhas)

    def test_sao_os_treze_anteriores_sem_o_proprio_dia(self):
        d = operacao.dias_iguais(self.dia)
        self.assertEqual((len(d), str(d[0].date()), str(d[-1].date())), (13, "2026-09-23", "2026-12-16"))
        self.assertEqual({x.weekday() for x in d}, {2})

    def test_faixa_por_hora_ignora_o_dia_incompleto_e_conta_a_amostra(self):
        self.liquida.loc["2026-12-16", 3] = math.nan
        f = operacao.faixa_por_hora(series(liquida=self.liquida), self.dia)
        self.assertEqual((f.amostra, f.minimo[20], f.maximo[20], f.maximo[3]), (12, 102, 113, 0))

    def test_sem_nenhum_dia_igual_a_faixa_fica_vazia(self):
        f = operacao.faixa_por_hora(series(liquida=self.liquida.loc["2026-12-22":]), self.dia)
        self.assertEqual(f.amostra, 0)
        self.assertTrue(f.minimo.isna().all() and f.maximo.isna().all())

    def test_maior_rampa_de_cada_dia_igual(self):
        r = operacao.maiores_rampas(series(liquida=self.liquida), operacao.dias_iguais(self.dia))
        self.assertEqual(r.tolist(), [float(100 + i) for i in range(13, 0, -1)])

    def test_dia_sem_a_vespera_fica_fora_porque_a_rampa_dele_nao_e_inteira(self):
        self.liquida.loc["2026-12-15", 22] = math.nan
        r = operacao.maiores_rampas(series(liquida=self.liquida), operacao.dias_iguais(self.dia))
        self.assertEqual(r.isna().tolist(), [False] * 12 + [True])


class TresAnos(unittest.TestCase):
    """Janelas de 91 dias, deslocadas em 364 para manter os dias da semana."""

    dia = date(2026, 12, 23)

    def test_as_janelas_guardam_o_dia_da_semana_e_o_ano_do_dia_da_pagina(self):
        self.assertEqual([(a, str(f.date())) for a, f in operacao.fins_por_ano(self.dia)], [(2024, "2024-12-25"), (2025, "2025-12-24"), (2026, "2026-12-23")])
        # 31/12/2026 menos 364 dias cai em 01/01/2026: o rótulo não pode repetir 2026.
        self.assertEqual([a for a, _ in operacao.fins_por_ano(date(2026, 12, 31))], [2024, 2025, 2026])

    def test_perfil_separa_os_tipos_de_dia_e_ignora_o_incompleto(self):
        d = pd.date_range(end="2026-12-23", periods=91, freq="D")
        liquida = pd.DataFrame([[{5: 7, 6: 2}.get(x.weekday(), 10)] * 24 for x in d], index=d, columns=range(24), dtype=float)
        liquida.loc["2026-12-22"] = 1000
        s = series(liquida=liquida, incompletos=frozenset([pd.Timestamp("2026-12-22")]))
        self.assertEqual(operacao.perfil(s, d[-1], operacao.TIPOS_DE_DIA["segunda a sexta"]).tolist(), [10] * 24)
        self.assertEqual(operacao.perfil(s, d[-1], operacao.TIPOS_DE_DIA["domingo"]).tolist(), [2] * 24)

    def test_rampa_por_ano_conta_os_dias_e_deixa_vazio_o_ano_sem_dado(self):
        d = pd.date_range(end="2026-12-23", periods=92, freq="D")
        liquida = pd.DataFrame([[0] * 15 + [60 if x.weekday() == 6 else 30] * 9 for x in d], index=d, columns=range(24), dtype=float)
        # Falta a véspera de um domingo.
        liquida.loc["2026-12-19"] = math.nan
        t = operacao.rampa_por_ano(series(liquida=liquida), self.dia)
        self.assertEqual(list(zip(t.tipo_de_dia, t.ano)), [(k, a) for k in ("segunda a sexta", "domingo") for a in (2024, 2025, 2026)])
        self.assertEqual(t.dias.tolist(), [0, 0, 65, 0, 0, 12])
        self.assertEqual(t.iloc[2][["media", "limite_inferior", "limite_superior"]].tolist(), [30, 30, 30])
        self.assertEqual(t.iloc[5].media, 60)
        self.assertTrue(t.iloc[0][["media", "limite_inferior", "limite_superior"]].isna().all())


class ValorSuspeito(unittest.TestCase):
    """Uma hora de solar 100 vezes maior, numa quarta-feira da comparação, com a marca da coleta."""

    dia, erro = date(2026, 12, 23), pd.Timestamp("2026-12-09")

    def setUp(self):
        d = pd.date_range(end=self.dia, periods=100, freq="D")
        linhas = [(x, h, s, f, 200.0, "completo") for x in d for h in range(24) for s in ("NE", "S") for f in ("solar", "eolica", "hidraulica")]
        self.geracao = pd.DataFrame(linhas, columns=["dia", "hora", "subsistema", "fonte", "geracao_mwmed", "qualidade"])
        self.liquida = pd.DataFrame(50000.0, index=d, columns=range(24))

    def com_erro(self, fonte="solar", marca="suspeito"):
        g = self.geracao
        g.loc[(g.dia == self.erro) & (g.hora == 12) & (g.subsistema == "NE") & (g.fonte == fonte), ["geracao_mwmed", "qualidade"]] = [20000.0, marca]
        if fonte in operacao.FONTES_DA_LIQUIDA:
            self.liquida.loc[self.erro, 12] -= 19800
        return series(liquida=self.liquida, liquida_das_contas=operacao.liquida_das_contas(self.liquida, g))

    def test_a_faixa_a_rampa_e_o_perfil_usam_a_hora_trocada(self):
        s = self.com_erro()
        f = operacao.faixa_por_hora(s, self.dia)
        self.assertEqual((f.minimo[12], f.maximo[12], f.amostra), (50000, 50000, 13))
        self.assertEqual(operacao.maiores_rampas(s, operacao.dias_iguais(self.dia)).tolist(), [0.0] * 13)
        self.assertEqual(operacao.perfil(s, self.dia, operacao.TIPOS_DE_DIA["segunda a sexta"]).tolist(), [50000] * 24)
        self.assertEqual(operacao.rampa_por_ano(s, self.dia).iloc[2].media, 0)

    def test_o_proprio_dia_continua_como_a_fonte_publicou(self):
        s = self.com_erro()
        m = operacao.menor_carga_liquida(s, self.erro.date())
        self.assertEqual((m.valor, m.hora), (30200, 12))
        self.assertEqual(operacao.maior_rampa(s, self.erro.date(), 1).valor, 19800)
        self.assertEqual(operacao.carga_liquida_dos_ultimos_dias(s, self.erro.date(), 1).loc[self.erro, 12], 30200)
        self.assertEqual(operacao.media_por_dia(s, self.erro.date(), 1).carga_liquida.iloc[0], 50000 - 19800 / 24)

    def test_so_a_marca_de_suspeito_e_as_fontes_da_conta_trocam(self):
        for caso in ({"marca": "completo"}, {"marca": "parcial"}, {"fonte": "hidraulica"}):
            with self.subTest(caso):
                self.setUp()
                s = self.com_erro(**caso)
                self.assertIs(s.liquida_das_contas, self.liquida)

    def test_a_hora_sem_carga_liquida_continua_vazia(self):
        self.liquida.loc[self.erro, 12] = math.nan
        self.assertTrue(math.isnan(self.com_erro().liquida_das_contas.loc[self.erro, 12]))


class Geracao(unittest.TestCase):
    def test_uma_coluna_por_fonte_e_nada_em_dia_incompleto(self):
        g = {f: dias("2026-12-01", [i, i]) for i, f in enumerate(operacao.FONTES)}
        s = series(liquida=dias("2026-12-01", [1, 1]), geracao=g, incompletos=frozenset([pd.Timestamp("2026-12-02")]))
        self.assertEqual(operacao.geracao_do_dia(s, date(2026, 12, 1)).iloc[5].to_dict(), dict(zip(operacao.FONTES, range(6))))
        self.assertIsNone(operacao.geracao_do_dia(s, date(2026, 12, 2)))


class Cortes(unittest.TestCase):
    def setUp(self):
        self.linhas = tabela(
            CORTES,
            [
                ("2026-11-05", 10, "NE", "eolica", "ENE", 100.0),
                ("2026-12-10", 10, "NE", "solar", "CNF", 7.0),
                ("2026-12-11", 10, "NE", "eolica", "ENE", 30.0),
                ("2026-12-11", 11, "SE", "solar", "REL", 12.0),
                ("2026-12-13", 10, "S", "eolica", "ENE", 6.0),
            ],
        )
        self.usinas = tabela(
            USINAS,
            [("2026-11-05", "BA", "eolica", 100.0), ("2026-12-11", "RN", "eolica", 30.0), ("2026-12-11", "MG", "solar", 12.0), ("2026-12-13", "RS", "eolica", 6.0), ("2026-12-13", "PI", "solar", 0.0)],
        )
        self.s = series(cortes=self.linhas, usinas=self.usinas)

    def test_dia_sem_corte_e_zero_e_dia_nao_apurado_e_vazio(self):
        d = operacao.corte_por_dia(self.s, date(2026, 12, 14), 4)
        self.assertEqual(d.eolica.tolist()[:3], [30, 0, 6])
        self.assertTrue(d.iloc[3].isna().all())

    def test_a_solar_comeca_no_primeiro_mes_dela(self):
        d = operacao.corte_por_dia(self.s, date(2026, 12, 13), 14)
        self.assertEqual(int(d.eolica.isna().sum()), 0)
        self.assertEqual(int(d.solar.isna().sum()), 1)
        self.assertTrue(math.isnan(d.solar.loc["2026-11-30"]))

    def test_a_fonte_que_atrasa_fica_vazia_e_nao_zero(self):
        s = series(cortes=self.linhas, apurados=apurados(self.linhas, [], solar="2026-12-12"))
        d = operacao.corte_por_dia(s, date(2026, 12, 13), 2)
        self.assertEqual(d.eolica.tolist(), [0, 6])
        self.assertEqual(d.solar.isna().tolist(), [False, True])

    def test_dia_coletado_sem_corte_nenhum_e_zero(self):
        s = series(cortes=self.linhas, apurados=apurados(self.linhas, [], "2026-12-14", "2026-12-14"))
        self.assertEqual(operacao.corte_por_dia(s, date(2026, 12, 14), 1).iloc[0].tolist(), [0, 0])

    def test_o_volume_usa_a_energia_final_da_regra_atual(self):
        antigas = {"energia_nao_gerada_mwh": 9e9, "energia_nao_gerada_final_mwh": 8e9}
        s = series(cortes=self.linhas.assign(**antigas), usinas=self.usinas.assign(**antigas))
        dia = date(2026, 12, 13)
        self.assertEqual(operacao.CORTE, "energia_nao_gerada_regra_atual_mwh")
        self.assertEqual(operacao.corte_por_dia(s, dia, 3).eolica.tolist(), [30, 0, 6])
        self.assertEqual(operacao.corte_por_razao(s, dia, 3).sum().tolist(), [36, 12])
        self.assertEqual(operacao.corte_por_estado(s, dia, 3).total.sum(), 48)

    def test_a_etiqueta_diz_quando_o_valor_e_conta_da_asymptora(self):
        def etiqueta(inicio, fim):
            return operacao.etiqueta_do_corte({"inicio": inicio, "fim": fim}, "preliminar")

        self.assertEqual(etiqueta("2026-11-24", "2026-12-23"), "preliminar")
        self.assertEqual(etiqueta("2025-08-01", "2026-08-31"), "preliminar")
        self.assertEqual(etiqueta("2025-07-31", "2025-08-29"), "calculado")
        self.assertEqual(etiqueta("2026-08-02", "2026-09-01"), "calculado")
        self.assertEqual(etiqueta("2026-09-30", "2026-10-29"), "calculado")
        self.assertEqual(etiqueta("2026-10-01", "2026-10-30"), "preliminar")
        self.assertEqual(etiqueta("2025-12-24", "2026-12-23"), "calculado")

    def geracao(self, **mwh):
        """24 horas iguais nos dias 11 a 13/12, por submercado e fonte: NE_eolica=1.0."""
        return tabela(APURADA, [(f"2026-12-{d}", h, *par.split("_"), v) for par, v in mwh.items() for d in (11, 12, 13) for h in range(24)])

    def test_a_parcela_soma_antes_de_dividir(self):
        s = series(cortes=self.linhas, apurada=self.geracao(NE_eolica=1.0, S_eolica=0.25, SE_solar=0.5))
        p = operacao.parcela_cortada(s, date(2026, 12, 13), 3)
        # NE: 30 / (30 + 72); S: 6 / (6 + 18); SE: 12 / (12 + 36); SIN: 48 / (48 + 126).
        self.assertAlmostEqual(p["NE"], 100 * 30 / 102)
        self.assertAlmostEqual(p["S"], 25)
        self.assertAlmostEqual(p["SE"], 25)
        self.assertAlmostEqual(p["SIN"], 100 * 48 / 174)
        self.assertTrue(math.isnan(p["N"]), "sem corte e sem geração, não há parcela")

    def test_submercado_com_geracao_e_sem_corte_tem_parcela_zero(self):
        s = series(cortes=self.linhas, apurada=self.geracao(N_eolica=1.0, SE_solar=1.0))
        self.assertEqual(operacao.parcela_cortada(s, date(2026, 12, 13), 3)["N"], 0)

    def test_a_parcela_fica_vazia_quando_falta_corte_ou_geracao(self):
        inteira = self.geracao(NE_eolica=1.0, SE_solar=0.5)
        dia = date(2026, 12, 13)
        sem_hora = inteira[~((inteira.dia == "2026-12-12") & (inteira.hora == 5) & (inteira.fonte == "eolica"))]
        sem_valor = inteira.assign(geracao_verificada_mwh=inteira.geracao_verificada_mwh.where(inteira.index != 0))
        sem_dia = inteira[~((inteira.dia == "2026-12-12") & (inteira.fonte == "solar"))]
        sem_fonte = inteira[inteira.fonte == "eolica"]
        for nome, apurada in {"hora": sem_hora, "valor": sem_valor, "dia": sem_dia, "fonte": sem_fonte}.items():
            with self.subTest(nome):
                self.assertTrue(operacao.parcela_cortada(series(cortes=self.linhas, apurada=apurada), dia, 3).isna().all())
        atrasada = series(cortes=self.linhas, apurada=inteira, apurados=apurados(self.linhas, [], solar="2026-12-12"))
        self.assertTrue(operacao.parcela_cortada(atrasada, dia, 3).isna().all())

    def test_submercado_novo_na_geracao_e_erro(self):
        with self.assertRaisesRegex(ValueError, "submercado desconhecido na geração apurada: XX"):
            operacao.parcela_cortada(series(cortes=self.linhas, apurada=self.geracao(XX_eolica=1.0, SE_solar=1.0)), date(2026, 12, 13), 3)

    def test_o_ultimo_dia_de_cada_fonte_vem_do_estado_da_coleta(self):
        with tempfile.TemporaryDirectory() as pasta:
            (Path(pasta) / "estado").mkdir()
            conjuntos = {"restricao_coff_eolica_usi": {"cobre_ate": "2026-12-25"}, "restricao_coff_fotovoltaica": {"cobre_ate": "2026-12-24"}}
            (Path(pasta) / "estado" / "coleta.json").write_text(json.dumps({"conjuntos": conjuntos}), encoding="utf-8")
            self.assertEqual({f: d.day for f, d in operacao.coletado_ate(Path(pasta)).items()}, {"eolica": 25, "solar": 24})

    def test_razao_que_nao_se_conhece_e_erro(self):
        linhas = self.linhas.replace({"razao": {"REL": "XYZ"}})
        with self.assertRaisesRegex(ValueError, "razao desconhecido nos cortes: XYZ"):
            operacao.corte_por_razao(series(cortes=linhas), date(2026, 12, 13), 3)

    def test_linha_sem_a_energia_final_nao_tira_o_mes(self):
        falta = [("2026-12-12", "restricao_coff_fotovoltaica", "cortes finais solar NE", "parcial", None)]
        self.assertEqual(len(apurados(self.linhas, falta)["solar"]), len(apurados(self.linhas, [])["solar"]))

    def test_mes_sem_arquivo_esvazia_a_janela_so_da_fonte(self):
        falta = [("2026-12-01", "restricao_coff_fotovoltaica", "cortes solar", "ausente", None)]
        s = series(cortes=self.linhas, apurados=apurados(self.linhas, falta))
        soma = operacao.corte_por_razao(s, date(2026, 12, 13), 3)
        self.assertEqual(soma.eolica.to_dict(), {"REL": 0, "CNF": 0, "ENE": 36, "PAR": 0})
        self.assertTrue(soma.solar.isna().all())

    def test_por_razao_por_submercado_e_por_hora(self):
        d = date(2026, 12, 13)
        self.assertEqual(operacao.corte_por_razao(self.s, d, 3).sum(axis=1).to_dict(), {"REL": 12, "CNF": 0, "ENE": 36, "PAR": 0})
        self.assertEqual(operacao.corte_por_submercado(self.s, d, 3).sum(axis=1).to_dict(), {"SE": 12, "S": 6, "NE": 30, "N": 0})
        por_hora = operacao.corte_por_hora(self.s, d, 3)
        # 36 MWh às 10h em três dias, um deles sem corte: média de 12, e não de 18.
        self.assertEqual((por_hora.eolica[10], por_hora.solar[11], por_hora.solar[10]), (12, 4, 0))

    def test_por_razao_e_dia(self):
        t = operacao.corte_por_razao_e_dia(self.s, date(2026, 12, 13), 3)
        self.assertEqual(len(t), 12)
        self.assertEqual(t.loc[(pd.Timestamp("2026-12-11"), "REL"), "solar"], 12)
        self.assertEqual(t.loc[pd.Timestamp("2026-12-12")].sum().sum(), 0)

    def test_por_estado_deixa_fora_quem_nao_teve_corte(self):
        t = operacao.corte_por_estado(self.s, date(2026, 12, 13), 3)
        self.assertEqual(t.total.to_dict(), {"RN": 30, "MG": 12, "RS": 6})
        self.assertEqual(list(t.index), ["RN", "MG", "RS"])

    def test_por_estado_e_mes_vai_so_ate_o_dia(self):
        t = operacao.corte_por_estado_e_mes(self.s, date(2026, 12, 12), 2)
        self.assertEqual(list(t.index), [("2026-11", "BA"), ("2026-12", "MG"), ("2026-12", "RN")])
        self.assertEqual(t.loc[("2026-11", "BA"), "eolica"], 100)

    def test_mes_sem_arquivo_das_duas_fontes_aparece_vazio(self):
        falta = [("2026-11-01", c, "cortes", "ausente", None) for c in ("restricao_coff_eolica_usi", "restricao_coff_fotovoltaica")]
        s = series(cortes=self.linhas, usinas=self.usinas, apurados=apurados(self.linhas, falta))
        t = operacao.corte_por_estado_e_mes(s, date(2026, 12, 13), 2)
        self.assertEqual(t.index.get_level_values("mes").tolist(), ["2026-11"] + ["2026-12"] * 3)
        self.assertTrue(t.iloc[0].isna().all())
        self.assertTrue(pd.isna(t.index[0][1]))


class Intercambio(unittest.TestCase):
    def test_as_duas_convencoes_dao_o_mesmo_fluxo(self):
        par_fixo = tabela(FLUXOS, [("2025-01-01", "NE", "SE", 100.0, None), ("2025-01-01", "NE", "SE", -40.0, None)])
        par_do_fluxo = tabela(FLUXOS, [("2025-01-01", "NE", "SE", 100.0, None), ("2025-01-01", "SE", "NE", 40.0, None)])
        esperado = [operacao.Fluxo("NE", "SE", 30, None)]
        self.assertEqual(operacao.intercambio(par_fixo, date(2025, 1, 1)), esperado)
        self.assertEqual(operacao.intercambio(par_do_fluxo, date(2025, 1, 1)), esperado)

    def test_programado_no_sentido_oposto_fica_negativo(self):
        t = tabela(FLUXOS, [("2026-01-01", "N", "SE", 10.0, 5.0), ("2026-01-01", "SE", "N", 4.0, 25.0), ("2026-01-01", "S", "SE", 90.0, 80.0)])
        self.assertEqual(operacao.intercambio(t, date(2026, 1, 1)), [operacao.Fluxo("S", "SE", 90, 80), operacao.Fluxo("N", "SE", 3, -10)])
        self.assertIsNone(operacao.intercambio(t, date(2026, 1, 2)))

    def test_programado_em_parte_do_dia_nao_vira_media(self):
        t = tabela(FLUXOS, [("2026-01-01", "N", "SE", 10.0, 5.0), ("2026-01-01", "N", "SE", 20.0, None)])
        self.assertEqual(operacao.intercambio(t, date(2026, 1, 1)), [operacao.Fluxo("N", "SE", 15, None)])


class Armazenamento(unittest.TestCase):
    def test_a_bateria_paga_a_perda(self):
        precos = pd.Series([10.0, 20.0, 100.0, 200.0])
        self.assertEqual(operacao.margem_da_bateria(precos, 1, 0.8), 200 - 10 / 0.8)
        self.assertEqual(operacao.margem_da_bateria(precos, 2, 1), 150 - 15)
        self.assertLess(operacao.margem_da_bateria(pd.Series([100.0] * 4), 1), 0)
        with self.assertRaises(ValueError):
            operacao.margem_da_bateria(precos, 3)

    def test_uma_linha_por_submercado_com_a_primeira_hora_do_empate(self):
        horas = [50.0] * 24
        horas[3] = horas[4] = 0.0
        horas[18] = horas[19] = 200.0
        s = series(cmo={x: dias("2026-12-01", [horas]) for x in operacao.SUBMERCADOS})
        t = operacao.janela_para_armazenamento(s, date(2026, 12, 1))
        self.assertEqual(t.loc["N", ["diferenca", "hora_mais_cara", "hora_mais_barata", "bateria_2h"]].tolist(), [200, 18, 3, 200])
        self.assertEqual(t.loc["N", "bateria_4h"], 125 - 25 / 0.85)

    def test_sem_uma_hora_em_um_submercado_nao_ha_tabela(self):
        cmo = {x: dias("2026-12-01", [10]) for x in operacao.SUBMERCADOS} | {"S": dias("2026-12-01", [[math.nan] + [10] * 23])}
        self.assertIsNone(operacao.janela_para_armazenamento(series(cmo=cmo), date(2026, 12, 1)))
        self.assertTrue(operacao.diferenca_no_dia(cmo["S"]).isna().all())


class Montagem(unittest.TestCase):
    """O arquivo da página, com dados pequenos. O formato inteiro é conferido em test_montar.py."""

    dia = date(2026, 12, 23)

    def test_a_hora_vai_para_a_tela_com_o_artigo_certo(self):
        self.assertEqual([operacao.na_hora(h) for h in (0, 1, 10)], ["às 0h", "à 1h", "às 10h"])
        self.assertEqual(operacao.das_horas(18, 3), "das 15h às 18h")
        self.assertEqual(operacao.das_horas(1, 3), "das 22h do dia anterior à 1h")
        self.assertEqual(operacao.das_horas(4, 3), "da 1h às 4h")
        self.assertEqual(operacao.das_horas(3, 3), "das 0h às 3h")

    def test_unidades_parcelas_e_ordem_das_series(self):
        d = pd.date_range(end="2026-12-23", periods=830, freq="D")
        # Em MWmed: 20.000 até as 15h; depois, 20 mil a mais e 100 por dia da série.
        liquida = pd.DataFrame([[20000.0] * 15 + [40000.0 + 100 * i] * 9 for i in range(830)], index=d, columns=range(24))
        liquida.iloc[:, 3] = [10000.0 + i for i in range(830)]
        cortes = tabela(CORTES, [("2026-12-01", 10, "NE", "eolica", "ENE", 3000.0), ("2026-12-02", 11, "SE", "solar", "CNF", 1000.0)])
        trinta = [d.date() for d in pd.date_range(end="2026-12-23", periods=30)]
        apurada = tabela(APURADA, [(d, h, x, f, 10.0) for x, f in (("NE", "eolica"), ("SE", "solar")) for d in trinta for h in range(24)])
        s = series(liquida=liquida, cortes=cortes, apurada=apurada, geracao={f: liquida for f in operacao.FONTES}, cmo={x: liquida for x in operacao.SUBMERCADOS},
                   apurados={f: pd.date_range("2026-01-01", "2026-12-23") for f in operacao.FONTES_CORTADAS})
        i, g = operacao._indicadores(s, self.dia), operacao._graficos(s, self.dia)
        self.assertEqual((i["menor_carga_liquida"]["valor"], i["menor_carga_liquida"]["recorte"]), (10.829, "às 3h"))
        self.assertEqual([i["menor_carga_liquida"]["referencia"][k] for k in ("minimo", "maximo", "amostra", "descricao")], [10.738, 10.822, 13, "13 quartas-feiras anteriores"])
        self.assertEqual((i["maior_rampa"]["valor"], i["maior_rampa"]["recorte"]), (102.9, "das 12h às 15h"))
        self.assertEqual([i["maior_rampa"]["referencia"][k] for k in ("minimo", "maximo")], [93.8, 102.2])
        self.assertEqual(i["corte_30_dias"]["valor"], 4)
        self.assertEqual(g["corte-por-razao"]["series"][0]["valores"], [3, 0, 1, 0])
        self.assertEqual(g["parcela-por-razao"]["series"][0]["valores"], [75, 0, 25, 0])
        self.assertEqual(g["corte-por-submercado"]["series"][0]["valores"], [1, 0, 3, 0])
        # Cada par gerou 7.200 MWh: 4.000 / 18.400 no SIN, 1.000 / 8.200 no SE/CO e 3.000 / 10.200 no NE.
        self.assertAlmostEqual(i["parcela_cortada"]["valor"], 21.73913, 5)
        self.assertEqual([v and round(v, 5) for v in g["parcela-cortada-por-submercado"]["series"][0]["valores"]], [12.19512, None, 29.41176, None])
        self.assertEqual([x["etiqueta"] for x in (i["corte_30_dias"], i["parcela_cortada"], g["corte-por-razao"], g["corte-12-meses"])], ["preliminar", "calculado", "preliminar", "calculado"])
        # Soma de usinas e média do dia são conta da Asymptora; a MMGD é estimada pelo ONS.
        self.assertEqual({f: g[f"geracao-{f}"]["etiqueta"] for f in operacao.FONTES}, dict.fromkeys(operacao.FONTES, "calculado") | {"mmgd": "estimado"})
        self.assertNotIn("publicado", {b["etiqueta"] for b in (*i.values(), *g.values())})
        self.assertEqual([(x["id"], x["rotulo"]) for x in g["carga-liquida-domingo"]["series"]], [("atual", "2026"), ("um_ano_antes", "2025"), ("dois_anos_antes", "2024")])
        self.assertEqual([x["valores"][3] for x in g["carga-liquida-domingo"]["series"]], [10.784, 10.42, 10.056])

    def test_corte_e_parcela_contra_a_mesma_janela_dos_outros_anos(self):
        # Um corte no último dia da janela de cada ano: 1.000, 3.000 e 8.000 MWh. Em 2023, só a eólica é apurada.
        anos = {2023: 500.0, 2024: 1000.0, 2025: 3000.0, 2026: 8000.0}
        fins = {a: date(a, 12, 23) for a in anos}
        cortes = tabela(CORTES, [(str(fins[a]), 10, "NE", "eolica", "ENE", v) for a, v in anos.items()])
        janelas = [d.date() for a in anos for d in operacao.janela(fins[a], operacao.JANELA)]
        apurada = tabela(APURADA, [(d, h, "NE", f, 10.0) for f in operacao.FONTES_CORTADAS for d in janelas for h in range(24) if f == "eolica" or d.year > 2023])
        apurados = {"eolica": pd.date_range("2022-01-01", "2026-12-23"), "solar": pd.date_range("2024-04-01", "2026-12-23")}
        i = operacao._indicadores(series(cortes=cortes, apurada=apurada, apurados=apurados), self.dia)
        corte, parcela = i["corte_30_dias"]["referencia"], i["parcela_cortada"]["referencia"]
        self.assertEqual([corte[k] for k in ("descricao", "minimo", "mediana", "maximo", "amostra")], ["mesma janela, 2024 a 2025", 1, 2, 3, 2])
        self.assertEqual((corte["posicao"]["situacao"], parcela["posicao"]["situacao"]), ("acima", "acima"))
        # Cada janela gerou 14.400 MWh: 1.000 / 15.400 em 2024 e 3.000 / 17.400 em 2025.
        self.assertEqual([round(parcela[k], 5) for k in ("minimo", "maximo")], [6.49351, 17.24138])
        for r in (corte, parcela):
            self.assertIn("calculado pela Asymptora", r["aviso"])
            self.assertIn("cresceu", r["aviso"])

    def test_anos_comparados_comecam_quando_as_duas_fontes_sao_apuradas(self):
        for dia, anos in (
            (date(2025, 4, 29), []),  # a janela de 2024 começa em 31/03, antes da solar
            (date(2025, 4, 30), [2024]),
            (date(2026, 12, 29), [2024, 2025]),
            (date(2027, 1, 4), [2025, 2026]),  # 06/12 a 04/01: a que acaba em 2024 começa em 2023
            (date(2028, 2, 29), [2025, 2026, 2027]),
        ):
            with self.subTest(dia=dia):
                self.assertEqual(list(operacao.anos_comparaveis(dia)), anos)
        self.assertIsNone(operacao.contra_outros_anos(lambda fim: 1.0, 1.0, date(2025, 4, 29)))
        r = operacao.contra_outros_anos(lambda fim: 1.0, 1.0, date(2027, 1, 4))
        self.assertEqual(r["descricao"], "mesma janela, 2024/25 a 2025/26")
        self.assertEqual(operacao.contra_outros_anos(lambda fim: 1.0, 1.0, date(2025, 4, 30))["descricao"], "mesma janela, 2024")

    def test_toda_tabela_leva_a_uma_ficha(self):
        vazio = {x: dias("2026-12-01", [1]) for x in operacao.SUBMERCADOS}
        t = operacao._tabelas(series(geracao={f: dias("2026-12-01", [1]) for f in operacao.FONTES}, cmo=vazio), self.dia)
        self.assertEqual({nome: b["metodo"] for nome, b in t.items() if not b["metodo"]}, {})
        self.assertEqual(t["intercambio"]["metodo"], "intercambio")

    def test_dia_incompleto_tem_motivo_e_nenhum_zero(self):
        s = series(incompletos=frozenset([pd.Timestamp(self.dia)]), geracao={f: dias("2026-12-01", [1]) for f in operacao.FONTES}, cmo={x: dias("2026-12-01", [1]) for x in operacao.SUBMERCADOS})
        blocos = operacao._indicadores(s, self.dia)
        for nome in ("menor_carga_liquida", "maior_rampa", "corte_30_dias", "parcela_cortada"):
            with self.subTest(nome):
                self.assertIsNone(blocos[nome]["valor"])
                self.assertTrue(blocos[nome]["motivo"])
        g = operacao._graficos(s, self.dia)
        for nome in ("carga-e-carga-liquida", "geracao-solar", "corte-por-razao", "parcela-por-razao", "parcela-cortada-por-submercado"):
            with self.subTest(nome):
                self.assertTrue(all(v is None for x in g[nome]["series"] for v in x["valores"]))
        t = operacao._tabelas(s, self.dia)
        for nome in ("intercambio", "janela-para-armazenamento", "corte-por-estado"):
            with self.subTest(nome):
                self.assertEqual(t[nome]["linhas"], [])
                self.assertTrue(t[nome]["motivo"])

    def test_total_do_estado_fica_vazio_sem_uma_das_fontes(self):
        usinas = pd.DataFrame([(pd.Timestamp("2026-12-23"), "RN", "eolica", 3000.0)], columns=USINAS)
        cortes = tabela(CORTES, [("2026-12-01", 10, "NE", f, "ENE", 1.0) for f in operacao.FONTES_CORTADAS])
        # Só a eólica cobre os 30 dias.
        s = series(liquida=dias("2026-12-01", [1]), usinas=usinas, cortes=cortes, cmo={x: dias("2026-12-01", [1]) for x in operacao.SUBMERCADOS},
                   apurados={"eolica": pd.date_range("2026-01-01", "2026-12-23"), "solar": pd.DatetimeIndex([])})
        self.assertEqual(operacao._tabelas(s, self.dia)["corte-por-estado"]["linhas"], [["RN", 3.0, None, None]])

    def test_carga_liquida_menos_o_corte_desconta_cada_hora(self):
        cortes = tabela(CORTES, [("2026-12-23", 10, "NE", "eolica", "ENE", 3000.0), ("2026-12-23", 10, "SE", "solar", "REL", 2000.0)])
        ate = {"eolica": "2026-12-23", "solar": "2026-12-23"}
        s = series(liquida=dias("2026-12-22", [50000, 50000]), cortes=cortes, apurados=apurados(cortes, [], **ate))
        self.assertEqual(operacao.menos_o_corte(s, self.dia).tolist(), [50000] * 10 + [45000] + [50000] * 13)
        # Sem o arquivo da solar, não se sabe quanto descontar.
        s = series(liquida=dias("2026-12-22", [50000, 50000]), cortes=cortes, apurados=apurados(cortes, [], eolica="2026-12-23", solar="2026-12-20"))
        self.assertTrue(operacao.menos_o_corte(s, self.dia).isna().all())


if __name__ == "__main__":
    unittest.main()
