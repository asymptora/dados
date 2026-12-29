"""Distribuição: médias ponderadas, períodos, dado que falta, percentual do limite e geração distribuída."""

import math
import unittest
from datetime import date

import pandas as pd

from coletor.distribuicao import FONTE, REGIAO
from indicadores import distribuicao, leitura, pagina

VAZIO = float("nan")
JANELA = "2025-08/2026-07"


def estado(periodo: str, uf: str, consumidores=100, dec=10.0, limite=12.0, fec=5.0, limite_fec=8.0, acima=VAZIO, acima_fec=VAZIO, meses=12) -> tuple:
    return (periodo, uf, REGIAO[uf], meses, consumidores, dec, fec, limite, limite_fec, acima, acima_fec)


COLUNAS = ["periodo", "uf", "regiao", "meses", "consumidores", "dec_horas", "fec_interrupcoes", "dec_limite_horas", "fec_limite_interrupcoes", "consumidores_acima_dec", "consumidores_acima_fec"]


def com_meses(linha: tuple) -> list[tuple]:
    """A linha do período e as dos seus meses, com o DEC e o FEC divididos por igual."""
    periodo, uf, _, meses, consumidores, dec, fec = linha[:7]
    return [linha, *(estado(mes, uf, consumidores, dec / meses, VAZIO, fec / meses, VAZIO, meses=1) for mes in distribuicao.meses_do_periodo(periodo)[:meses])]


def pais(periodo: str, **trocas) -> list[tuple]:
    """Os 27 estados iguais, menos os trocados: `pais("2025", SP={"dec": 4})`."""
    comum = {"acima": 0, "acima_fec": 0} if len(periodo) == 4 else {}
    return [x for uf in sorted(REGIAO) for x in com_meses(estado(periodo, uf, **comum | trocas.get(uf, {})))]


def tabela(*linhas) -> pd.DataFrame:
    # O ano e a janela têm meses em comum: a linha igual entra uma vez só.
    return pd.DataFrame([x for grupo in linhas for x in (grupo if isinstance(grupo, list) else [grupo])], columns=COLUNAS).drop_duplicates()


def geracao(*linhas) -> pd.DataFrame:
    """(periodo, uf, fonte, empreendimentos, potencia_kw)"""
    return pd.DataFrame(linhas, columns=["periodo", "uf", "fonte", "empreendimentos", "potencia_kw"])


def exatos(valores) -> list:
    """Sem o ruído da soma de doze parcelas em ponto flutuante."""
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
    """Itens 202 a 204 do Módulo 8 do Prodist: cada mês pesa pelos seus consumidores."""

    def meses(self, uf, dec, consumidores):
        # A linha do período traz de propósito outro DEC: ele não pode ser usado.
        linhas = [estado(m, uf, n, d, VAZIO, d, VAZIO, meses=1) for m, d, n in zip(distribuicao.meses_do_periodo(JANELA), dec, consumidores)]
        return [estado(JANELA, uf, round(sum(consumidores) / 12), dec=999, fec=999), *linhas]

    def test_os_meses_de_cada_periodo(self):
        self.assertEqual(distribuicao.meses_do_periodo("2025"), [f"2025-{m:02d}" for m in range(1, 13)])
        self.assertEqual((distribuicao.meses_do_periodo(JANELA)[0], distribuicao.meses_do_periodo(JANELA)[4:6], distribuicao.meses_do_periodo(JANELA)[-1]), ("2025-08", ["2025-12", "2026-01"], "2026-07"))

    def test_mes_com_mais_consumidores_pesa_mais(self):
        # 11 meses de 1 hora com 100 consumidores e um de 3 horas com 400: 2.300 / 125. A soma daria 14.
        e = distribuicao.por_estado(tabela(self.meses("SP", [1] * 11 + [3], [100] * 11 + [400])), JANELA)
        self.assertAlmostEqual(e.dec["SP"], 18.4)
        self.assertAlmostEqual(e.fec["SP"], 18.4)

    def test_consumidores_iguais_dao_a_soma_dos_meses(self):
        e = distribuicao.por_estado(tabela(self.meses("SP", range(12), [100] * 12)), JANELA)
        self.assertAlmostEqual(e.dec["SP"], 66)

    def test_o_brasil_junta_os_estados_mes_a_mes(self):
        # Em agosto, São Paulo tem 3 horas e 2.600 consumidores; no resto, zero. Os outros 26 têm zero e 100.
        t = tabela(*[self.meses(uf, [0] * 12, [100] * 12) for uf in REGIAO if uf != "SP"], self.meses("SP", [3] + [0] * 11, [2600] + [100] * 11))
        # 7.800 horas de consumidor sobre a média mensal: (5.200 + 11 x 2.700) / 12.
        self.assertAlmostEqual(distribuicao.do_brasil(t, JANELA)["dec"], 7800 / ((5200 + 11 * 2700) / 12))

    def test_faltando_a_linha_de_um_mes_fica_vazio(self):
        t = tabela(self.meses("SP", [1] * 12, [100] * 12)[:-1])
        self.assertTrue(math.isnan(distribuicao.por_estado(t, JANELA).dec["SP"]))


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
        t = tabela(*(com_meses(estado(JANELA, uf, dec=dec, limite=limite)) for uf, dec, limite in (("AC", 24, 40), ("SP", 6, 8), ("BA", 9, 12), ("PI", 11, 10))))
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
        return distribuicao._indicadores(t), distribuicao._graficos(t), distribuicao._tabelas(distribuicao.Series(t, geracao(("2026-12", "SP", "solar", 10, 5000.0))))

    def test_doze_meses_e_ano_completo_nao_se_misturam(self):
        i, g, t = self.blocos(SP={"dec": 11.4})
        self.assertEqual((i["dec"]["valor"], i["dec"]["limite"], i["dec"]["periodo"]), (10.051852, 12, {"inicio": "2026-01-01", "fim": "2026-12-31"}))
        self.assertEqual((i["consumidores_acima_do_limite"]["valor"], i["consumidores_acima_do_limite"]["periodo"]), (1, {"inicio": "2025-01-01", "fim": "2025-12-31"}))
        self.assertEqual((i["estado_mais_perto_do_limite"]["valor"], i["estado_mais_perto_do_limite"]["recorte"]), (95, "SP"))
        self.assertEqual((g["dec-e-limite-por-ano"]["eixo"], g["dec-e-limite-por-ano"]["series"][0]["valores"]), (["2024", "2025"], [10, 11]))
        self.assertEqual(g["consumidores-acima-por-ano"]["series"][0]["valores"], [1.851852, 1])
        linhas = t["continuidade-por-estado"]
        self.assertEqual(linhas["linhas"][-2], ["SP", 100, 11.4, 12, 5, 8, 27])
        self.assertIn("em 2025", linhas["colunas"][-1]["rotulo"])

    def test_estado_incompleto_tem_motivo_e_nenhum_zero(self):
        i, g, t = self.blocos(SC={"meses": 11})
        for nome in ("dec", "fec"):
            self.assertEqual((i[nome]["valor"], i[nome]["motivo"], "limite" in i[nome]), (None, distribuicao.SEM_OS_12_MESES, False))
        self.assertEqual((g["dec-por-estado"]["eixo"][-1], g["dec-por-estado"]["series"][0]["valores"][-1]), ("SC", None))
        self.assertEqual([x for x in t["continuidade-por-estado"]["linhas"] if x[0] == "SC"], [["SC", None, None, None, None, None, 0]])

    def test_o_dia_e_o_ultimo_que_os_dois_conjuntos_cobrem(self):
        real = pagina.contexto(leitura.RAIZ, "abcdef1", "2026-12-28T12:00:00-03:00")
        s = distribuicao.carregar()
        o = distribuicao.montar(real)
        meses = (distribuicao.janela(s.continuidade)[-7:], s.geracao.periodo.max())
        self.assertEqual(o["dia"][:7], min(meses))
        self.assertGreater((date.fromisoformat(o["dia"]) - date.fromisoformat(o["dia"][:7] + "-01")).days, 26)
        # A fonte é ODbL, e a licença vai dentro do arquivo.
        self.assertIn("ODbL", o["licencas"][0]["licenca"])


if __name__ == "__main__":
    unittest.main()
