"""Distribuição: médias ponderadas, períodos, dado que falta, percentual do limite e geração distribuída."""

import math
import unittest
from datetime import date

import pandas as pd

from coletor.distribuicao import FONTE, REGIAO
from indicadores import distribuicao, leitura, pagina

VAZIO = float("nan")
JANELA = "2025-08/2026-07"


def estado(periodo: str, uf: str, consumidores=100, dec=10.0, limite=12.0, fec=5.0, limite_fec=8.0, acima=VAZIO, acima_fec=VAZIO, meses=12, qualidade="completo") -> tuple:
    return (periodo, uf, REGIAO[uf], meses, consumidores, dec, fec, limite, limite_fec, acima, acima_fec, qualidade)


COLUNAS = ["periodo", "uf", "regiao", "meses", "consumidores", "dec_horas", "fec_interrupcoes", "dec_limite_horas", "fec_limite_interrupcoes", "consumidores_acima_dec", "consumidores_acima_fec", "qualidade"]


def pais(periodo: str, **trocas) -> list[tuple]:
    """Os 26 estados e o Distrito Federal iguais, menos os trocados: `pais("2025", SP={"dec": 4})`."""
    comum = {"acima": 0, "acima_fec": 0} if len(periodo) == 4 else {}
    return [estado(periodo, uf, **comum | trocas.get(uf, {})) for uf in sorted(REGIAO)]


def tabela(*linhas) -> pd.DataFrame:
    return pd.DataFrame([x for grupo in linhas for x in (grupo if isinstance(grupo, list) else [grupo])], columns=COLUNAS)


def geracao(*linhas) -> pd.DataFrame:
    """(periodo, uf, fonte, empreendimentos, potencia_kw)"""
    return pd.DataFrame(linhas, columns=["periodo", "uf", "fonte", "empreendimentos", "potencia_kw"]).assign(regiao=lambda g: g.uf.map(REGIAO))


def exatos(valores) -> list:
    """Sem o ruído da soma em ponto flutuante."""
    return [v if v is None else round(v, 9) for v in valores]


class Periodos(unittest.TestCase):
    def test_a_janela_e_a_que_termina_por_ultimo(self):
        self.assertEqual(distribuicao.janela(tabela(estado("2025-07/2026-06", "SP"), estado(JANELA, "SP"), estado("2026-07", "SP"), estado("2025-06/2026-05", "SP"))), JANELA)

    def test_sem_janela_e_erro(self):
        with self.assertRaisesRegex(ValueError, "janela de 12 meses"):
            distribuicao.janela(tabela(estado("2025", "SP")))

    def test_ano_em_curso_mes_e_janela_nao_sao_ano_completo(self):
        t = tabela(pais("2025"), pais("2024"), pais("2026", SP={"meses": 7}), pais(JANELA))
        self.assertEqual(distribuicao.anos_da_serie(t), ["2024", "2025"])

    def test_ultimo_ano_sem_um_estado_nao_e_completo(self):
        t = tabela(pais("2024"), [x for x in pais("2025") if x[1] != "AC"], pais(JANELA))
        self.assertEqual(distribuicao.anos_da_serie(t), ["2024"])

    def test_ano_incompleto_no_meio_nao_some_do_eixo(self):
        t = tabela(pais("2023"), [x for x in pais("2024") if x[1] != "AC"], pais("2025"), pais(JANELA))
        self.assertEqual(distribuicao.anos_da_serie(t), ["2023", "2024", "2025"])
        self.assertEqual(distribuicao._graficos(t)["dec-e-limite-por-ano"]["series"][0]["valores"], [10, None, 10])

    def test_sem_ano_completo_e_erro(self):
        with self.assertRaisesRegex(ValueError, "ano completo"):
            distribuicao.anos_da_serie(tabela(pais("2026", SP={"meses": 7})))

    def test_dias_do_primeiro_ao_ultimo_do_mes(self):
        self.assertEqual(distribuicao._dias("2027-03", "2028-02"), {"inicio": "2027-03-01", "fim": "2028-02-29"})


class Agregacao(unittest.TestCase):
    """O estado vem da linha do período; região e Brasil dão a conta do item 204 do Prodist."""

    MESES = [f"2025-{m:02d}" for m in range(8, 13)] + [f"2026-{m:02d}" for m in range(1, 8)]

    def estado(self, uf, dec, consumidores):
        """As linhas dos meses e a do período, pela conta do item 204."""
        media = sum(consumidores) / 12
        total = sum(d * n for d, n in zip(dec, consumidores)) / media
        return [estado(JANELA, uf, media, dec=total, fec=total), *(estado(m, uf, n, d, VAZIO, d, VAZIO, meses=1) for m, d, n in zip(self.MESES, dec, consumidores))]

    def test_o_brasil_da_a_mesma_conta_mes_a_mes(self):
        # Em agosto, São Paulo tem 3 horas e 2.600 consumidores; no resto, zero. Os outros 26 têm zero e 100.
        t = tabela(*[self.estado(uf, [0] * 12, [100] * 12) for uf in REGIAO if uf != "SP"], self.estado("SP", [3] + [0] * 11, [2600] + [100] * 11))
        # 7.800 horas de consumidor sobre a média mensal: (5.200 + 11 x 2.700) / 12.
        self.assertAlmostEqual(distribuicao.do_brasil(t, JANELA)["dec"], 7800 / ((5200 + 11 * 2700) / 12))

    def test_consumidores_errados_na_linha_do_mes_nao_mudam_a_conta(self):
        # O caso de Santa Catarina: a fonte publicou um consumidor por conjunto em um mês. A série
        # protege a linha do período e mantém o número publicado na do mês.
        t = tabela([x for x in pais(JANELA) if x[1] != "SC"], self.estado("SC", [1] * 12, [100] * 12))
        errada = t.copy()
        errada.loc[(errada.uf == "SC") & (errada.periodo == "2026-03"), "consumidores"] = 1
        self.assertEqual(distribuicao.do_brasil(t, JANELA), distribuicao.do_brasil(errada, JANELA))
        pd.testing.assert_frame_equal(distribuicao.por_regiao(t, JANELA), distribuicao.por_regiao(errada, JANELA))
        self.assertAlmostEqual(distribuicao.por_estado(errada, JANELA).dec["SC"], 12)


class Continuidade(unittest.TestCase):
    def test_a_media_e_ponderada_pelos_consumidores(self):
        # 26 estados com 100 consumidores e 10 horas; São Paulo com 2.600 e 4 horas.
        t = tabela(pais(JANELA, SP={"consumidores": 2600, "dec": 4, "limite": 6, "fec": 3, "limite_fec": 5}))
        b = distribuicao.do_brasil(t, JANELA)
        self.assertEqual(exatos(b[k] for k in ("consumidores", "dec", "limite_dec", "fec", "limite_fec")), [5200, 7, 9, 4, 6.5])

    def test_parcela_acima_do_limite_e_sobre_todos_os_consumidores(self):
        t = tabela(pais("2025", SP={"consumidores": 2400, "acima": 500, "acima_fec": 100}, AC={"acima": 25}))
        b = distribuicao.do_brasil(t, "2025")
        self.assertEqual((b["acima_dec"], b["acima_fec"]), (10.5, 2))

    def test_a_janela_nao_tem_parcela_acima_do_limite(self):
        b = distribuicao.do_brasil(tabela(pais(JANELA), pais("2025", SP={"acima": 50})), JANELA)
        self.assertEqual(exatos((b["dec"], b["acima_dec"], b["acima_fec"])), [10, None, None])

    def test_faltando_um_estado_o_brasil_fica_vazio(self):
        b = distribuicao.do_brasil(tabela([x for x in pais(JANELA) if x[1] != "AC"]), JANELA)
        self.assertEqual(set(b.values()), {None})

    def test_estado_com_onze_meses_deixa_vazios_ele_a_regiao_e_o_brasil(self):
        t = tabela(pais(JANELA, SC={"meses": 11}))
        self.assertIsNone(distribuicao.do_brasil(t, JANELA)["dec"])
        self.assertTrue(math.isnan(distribuicao.por_estado(t, JANELA).dec["SC"]))
        self.assertEqual(distribuicao.por_regiao(t, JANELA).dec.isna().to_dict(), {r: r == "Sul" for r in distribuicao.REGIOES})

    def test_limite_que_falta_nao_sai_da_media_dos_outros(self):
        b = distribuicao.do_brasil(tabela(pais(JANELA, RR={"limite": VAZIO})), JANELA)
        self.assertEqual(exatos((b["dec"], b["limite_dec"], b["limite_fec"])), [10, None, 8])

    def test_estado_repetido_e_erro(self):
        with self.assertRaisesRegex(ValueError, "repetido"):
            distribuicao.do_brasil(tabela(pais(JANELA), estado(JANELA, "SP", dec=11)), JANELA)

    def test_cada_regiao_so_com_os_seus_estados(self):
        t = tabela(pais(JANELA, PR={"dec": 4, "consumidores": 200}, SP={"dec": 2}))
        r = distribuicao.por_regiao(t, JANELA)
        self.assertEqual(list(r.index), ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"])
        self.assertEqual(r.dec.round(9).to_dict(), {"Norte": 10, "Nordeste": 10, "Centro-Oeste": 10, "Sudeste": 8, "Sul": 7})
        self.assertEqual(r.consumidores["Sul"], 400)

    def test_percentual_do_limite_do_proprio_estado_do_maior_ao_menor(self):
        # O Acre tem mais horas sem energia que São Paulo e está mais longe do limite dele.
        t = tabela(*(estado(JANELA, uf, dec=dec, limite=limite) for uf, dec, limite in (("AC", 24, 40), ("SP", 6, 8), ("BA", 9, 12), ("PI", 11, 10))))
        p = distribuicao.dec_do_limite(distribuicao.por_estado(t, JANELA))
        self.assertEqual(list(p.round(9).items()), [("PI", 110), ("BA", 75), ("SP", 75), ("AC", 60)])


class GeracaoDistribuida(unittest.TestCase):
    def test_soma_por_fonte_em_mw_so_do_ultimo_mes(self):
        mes, g = distribuicao.geracao_por_estado(geracao(
            ("2026-11", "SP", "solar", 1, 9000.0), ("2026-12", "SP", "solar", 10, 5000.0), ("2026-12", "SP", "termica", 2, 1500.0), ("2026-12", "AC", "solar", 3, 250.0)))
        self.assertEqual((mes, list(g.index)), ("2026-12", ["AC", "SP"]))
        self.assertEqual(g.loc["SP"].to_dict(), {"empreendimentos": 12, "solar": 5, "termica": 1.5, "hidraulica": 0, "eolica": 0, "outras": 0, "total": 6.5})

    def test_fonte_nova_interrompe_a_conta(self):
        with self.assertRaisesRegex(ValueError, "desconhecida: biogas"):
            distribuicao.geracao_por_estado(geracao(("2026-12", "SP", "biogas", 1, 1.0)))

    def test_conhece_todas_as_fontes_e_regioes_da_coleta(self):
        self.assertEqual(set(distribuicao.FONTES), {*FONTE.values(), "outras"})
        self.assertEqual((set(distribuicao.REGIOES), distribuicao.ESTADOS), (set(REGIAO.values()), len(REGIAO)))


class Montagem(unittest.TestCase):
    """O arquivo da página, com dados pequenos. O formato inteiro é conferido em test_montar.py."""

    def blocos(self, **trocas):
        em_curso = [estado("2026", uf, meses=7) for uf in REGIAO]
        t = tabela(pais("2024", SP={"acima": 50}), pais("2025", SP={"acima": 27, "dec": 37}), em_curso, pais("2026-01/2026-12", **trocas))
        return distribuicao._indicadores(t), distribuicao._graficos(t), distribuicao._tabelas(distribuicao.Series(t, geracao(("2026-12", "SP", "solar", 10, 5000.0), ("2026-12", "RJ", "termica", 2, 1500.0), ("2026-12", "BA", "eolica", 1, 250.0)), date(2026, 12, 27)))

    def test_doze_meses_e_ano_completo_nao_se_misturam(self):
        i, g, t = self.blocos(SP={"dec": 11.4})
        self.assertEqual((i["dec"]["valor"], i["dec"]["limite"], i["dec"]["periodo"]), (10.051852, 12, {"inicio": "2026-01-01", "fim": "2026-12-31"}))
        self.assertEqual((i["consumidores_acima_do_limite"]["valor"], i["consumidores_acima_do_limite"]["periodo"]), (1, {"inicio": "2025-01-01", "fim": "2025-12-31"}))
        self.assertEqual((i["estado_mais_perto_do_limite"]["valor"], i["estado_mais_perto_do_limite"]["recorte"]), (95, "SP"))
        self.assertEqual((g["dec-e-limite-por-ano"]["eixo"], g["dec-e-limite-por-ano"]["series"][0]["valores"]), (["2024", "2025"], [10, 11]))
        self.assertEqual(g["consumidores-acima-por-ano"]["series"][0]["valores"], [1.851852, 1])
        linhas = t["continuidade-por-estado"]
        self.assertEqual(linhas["linhas"][-2], ["SP", 100, 11.4, 12, 5, 8, 27, 0, "Sudeste", "completo"])
        self.assertEqual([c["rotulo"][-7:] for c in linhas["colunas"] if c["id"].startswith("acima")], ["em 2025"] * 2)

    def test_estado_incompleto_tem_motivo_e_nenhum_zero(self):
        i, g, t = self.blocos(SC={"meses": 11})
        for nome in ("dec", "fec"):
            self.assertEqual((i[nome]["valor"], i[nome]["motivo"], "limite" in i[nome]), (None, distribuicao.SEM_OS_12_MESES, False))
        self.assertEqual((g["dec-por-estado"]["eixo"][-1], g["dec-por-estado"]["series"][0]["valores"][-1]), ("SC", None))
        self.assertEqual([x for x in t["continuidade-por-estado"]["linhas"] if x[0] == "SC"], [["SC", None, None, None, None, None, 0, 0, "Sul", "completo"]])
        por_regiao = {x[0]: x[1:] for x in t["continuidade-por-regiao"]["linhas"]}
        self.assertEqual((por_regiao["Sul"], por_regiao["Brasil"]), ([None] * 5, [None] * 5))
        self.assertEqual(por_regiao["Norte"], [700, 10, 12, 5, 8])

    def test_a_marca_da_fonte_e_a_dos_doze_meses(self):
        # A do ano civil não vale para a janela: cada linha da tabela é a dos 12 meses.
        t = self.blocos(SC={"qualidade": "suspeito"})[2]["continuidade-por-estado"]["linhas"]
        self.assertEqual({x[0] for x in t if x[-1] != "completo"}, {"SC"})

    def test_regioes_em_ordem_com_o_brasil_no_fim(self):
        t = self.blocos(SP={"consumidores": 400, "dec": 5})[2]["continuidade-por-regiao"]["linhas"]
        self.assertEqual([x[0] for x in t], [*distribuicao.REGIOES, "Brasil"])
        # Sudeste: (400 x 5 + 300 x 10) / 700. Brasil: (400 x 5 + 2.600 x 10) / 3.000.
        self.assertEqual([(x[1], x[2]) for x in t if x[0] in ("Sudeste", "Brasil")], [(700, 7.142857), (3000, 9.333333)])

    def test_anos_com_dec_fec_e_as_duas_parcelas_acima_do_limite(self):
        t = self.blocos()[2]["continuidade-por-ano"]
        self.assertEqual(t["linhas"], [["2024", 10, 12, 5, 8, 1.851852, 0], ["2025", 11, 12, 5, 8, 1, 0]])
        self.assertEqual(t["periodo"], {"inicio": "2024-01-01", "fim": "2025-12-31"})
        self.assertEqual([c["id"] for c in t["colunas"]], ["ano", "dec", "limite_dec", "fec", "limite_fec", "acima_do_limite_dec", "acima_do_limite_fec"])

    def test_geracao_por_regiao_soma_os_estados(self):
        t = self.blocos()[2]
        self.assertEqual([x[-1] for x in t["geracao-distribuida"]["linhas"]], ["Nordeste", "Sudeste", "Sudeste"])
        # A soma dos empreendimentos de cada estado é conta da Asymptora.
        self.assertEqual(t["geracao-distribuida"]["etiqueta"], "calculado")
        linhas = {x[0]: x[1:] for x in t["geracao-distribuida-por-regiao"]["linhas"]}
        self.assertEqual(linhas["Sudeste"], [12, 5, 1.5, 0, 0, 0, 6.5])
        self.assertEqual(linhas["Brasil"], [13, 5, 1.5, 0, 0.25, 0, 6.75])
        self.assertEqual(list(linhas), [*distribuicao.REGIOES, "Brasil"])

    def test_periodo_da_geracao_acaba_no_dia_em_que_o_arquivo_chegou(self):
        for recebido, fim in ((date(2026, 12, 27), "2026-12-27"), (date(2026, 12, 31), "2026-12-31"), (date(2027, 1, 3), "2026-12-31")):
            with self.subTest(recebido=recebido):
                self.assertEqual(distribuicao.ate_o_arquivo("2026-12", recebido), {"inicio": "2026-12-01", "fim": fim})
        s = distribuicao.carregar()
        t = distribuicao._tabelas(s)
        for nome in ("geracao-distribuida", "geracao-distribuida-por-regiao"):
            with self.subTest(nome):
                self.assertEqual(t[nome]["periodo"]["fim"], min(t[nome]["periodo"]["fim"], str(s.recebido)))

    def test_o_dia_e_o_ultimo_que_os_dois_conjuntos_cobrem(self):
        real = pagina.contexto(leitura.RAIZ, "abcdef1", "2026-12-28T12:00:00-03:00")
        s = distribuicao.carregar()
        o = distribuicao.montar(real)
        meses = (distribuicao.janela(s.continuidade)[-7:], s.geracao.periodo.max())
        self.assertEqual((o["dia"][:7], o["versao_do_esquema"]), (min(meses), "1.1"))
        self.assertGreater((date.fromisoformat(o["dia"]) - date.fromisoformat(o["dia"][:7] + "-01")).days, 26)
        # A fonte é ODbL, e a licença vai dentro do arquivo.
        self.assertIn("ODbL", o["licencas"][0]["licenca"])


if __name__ == "__main__":
    unittest.main()
