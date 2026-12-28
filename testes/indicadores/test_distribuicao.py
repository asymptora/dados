"""Distribuição: médias ponderadas, períodos, dado que falta, percentual do limite e geração distribuída."""

import math
import unittest

import pandas as pd

from coletor.distribuicao import FONTE, REGIAO
from indicadores import distribuicao

VAZIO = float("nan")
JANELA = "2025-08/2026-07"


def estado(periodo: str, uf: str, consumidores=100, dec=10.0, limite=12.0, fec=5.0, limite_fec=8.0, acima=VAZIO, acima_fec=VAZIO, meses=12) -> tuple:
    return (periodo, uf, REGIAO[uf], meses, consumidores, dec, fec, limite, limite_fec, acima, acima_fec)


COLUNAS = ["periodo", "uf", "regiao", "meses", "consumidores", "dec_horas", "fec_interrupcoes", "dec_limite_horas", "fec_limite_interrupcoes", "consumidores_acima_dec", "consumidores_acima_fec"]


def pais(periodo: str, **trocas) -> list[tuple]:
    """Os 27 estados iguais, menos os trocados: `pais("2025", SP={"dec": 4})`."""
    comum = {"acima": 0, "acima_fec": 0} if len(periodo) == 4 else {}
    return [estado(periodo, uf, **comum | trocas.get(uf, {})) for uf in sorted(REGIAO)]


def tabela(*linhas) -> pd.DataFrame:
    return pd.DataFrame([x for grupo in linhas for x in (grupo if isinstance(grupo, list) else [grupo])], columns=COLUNAS)


def geracao(*linhas) -> pd.DataFrame:
    """(periodo, uf, fonte, empreendimentos, potencia_kw)"""
    return pd.DataFrame(linhas, columns=["periodo", "uf", "fonte", "empreendimentos", "potencia_kw"])


class Periodos(unittest.TestCase):
    def test_a_janela_e_a_que_termina_por_ultimo(self):
        self.assertEqual(distribuicao.janela(tabela(estado("2025-07/2026-06", "SP"), estado(JANELA, "SP"), estado("2026-07", "SP"), estado("2025-06/2026-05", "SP"))), JANELA)

    def test_sem_janela_e_erro(self):
        with self.assertRaisesRegex(ValueError, "janela de 12 meses"):
            distribuicao.janela(tabela(estado("2025", "SP")))

    def test_ano_em_curso_mes_e_janela_nao_sao_ano_completo(self):
        t = tabela(pais("2025"), pais("2024"), pais("2026", SP={"meses": 7}), estado("2025-12", "SP", meses=1), pais(JANELA))
        self.assertEqual(distribuicao.anos_da_serie(t), ["2024", "2025"])

    def test_ano_incompleto_no_meio_nao_some_do_eixo(self):
        t = tabela(pais("2023"), pais("2024")[1:], pais("2025"), pais(JANELA))
        self.assertEqual(distribuicao.anos_da_serie(t), ["2023", "2024", "2025"])
        self.assertEqual([distribuicao.do_brasil(t, ano)["dec"] for ano in ("2023", "2024", "2025")], [10, None, 10])

    def test_sem_ano_completo_e_erro(self):
        with self.assertRaisesRegex(ValueError, "ano completo"):
            distribuicao.anos_da_serie(tabela(pais("2026", SP={"meses": 7})))


class Continuidade(unittest.TestCase):
    def test_a_media_e_ponderada_pelos_consumidores(self):
        # 26 estados com 100 consumidores e 10 horas; São Paulo com 2.600 e 4 horas.
        t = tabela(pais(JANELA, SP={"consumidores": 2600, "dec": 4, "limite": 6, "fec": 3, "limite_fec": 5}))
        b = distribuicao.do_brasil(t, JANELA)
        self.assertEqual([b[k] for k in ("consumidores", "dec", "limite_dec", "fec", "limite_fec")], [5200, 7, 9, 4, 6.5])

    def test_parcela_acima_do_limite_e_sobre_todos_os_consumidores(self):
        t = tabela(pais("2025", SP={"consumidores": 2400, "acima": 500, "acima_fec": 100}, AC={"acima": 25}))
        b = distribuicao.do_brasil(t, "2025")
        self.assertEqual((b["acima_dec"], b["acima_fec"]), (10.5, 2))

    def test_a_janela_nao_tem_parcela_acima_do_limite(self):
        b = distribuicao.do_brasil(tabela(pais(JANELA), pais("2025", SP={"acima": 50})), JANELA)
        self.assertEqual((b["dec"], b["acima_dec"], b["acima_fec"]), (10, None, None))

    def test_faltando_um_estado_o_brasil_fica_vazio(self):
        b = distribuicao.do_brasil(tabela(pais(JANELA)[1:]), JANELA)
        self.assertEqual(set(b.values()), {None})

    def test_estado_com_onze_meses_deixa_vazios_ele_a_regiao_e_o_brasil(self):
        t = tabela(pais(JANELA, SC={"meses": 11}))
        self.assertIsNone(distribuicao.do_brasil(t, JANELA)["dec"])
        self.assertTrue(math.isnan(distribuicao.por_estado(t, JANELA).dec["SC"]))
        self.assertEqual(distribuicao.por_regiao(t, JANELA).dec.isna().to_dict(), {r: r == "Sul" for r in distribuicao.REGIOES})

    def test_limite_que_falta_nao_sai_da_media_dos_outros(self):
        b = distribuicao.do_brasil(tabela(pais(JANELA, RR={"limite": VAZIO})), JANELA)
        self.assertEqual((b["dec"], b["limite_dec"], b["limite_fec"]), (10, None, 8))

    def test_estado_repetido_e_erro(self):
        with self.assertRaisesRegex(ValueError, "repetido"):
            distribuicao.do_brasil(tabela(pais(JANELA), estado(JANELA, "SP")), JANELA)

    def test_cada_regiao_so_com_os_seus_estados(self):
        t = tabela(pais(JANELA, PR={"dec": 4, "consumidores": 200}, SP={"dec": 2}))
        r = distribuicao.por_regiao(t, JANELA)
        self.assertEqual(list(r.index), ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"])
        self.assertEqual(r.dec.to_dict(), {"Norte": 10, "Nordeste": 10, "Centro-Oeste": 10, "Sudeste": 8, "Sul": 7})
        self.assertEqual(r.consumidores["Sul"], 400)

    def test_percentual_do_limite_do_proprio_estado_do_maior_ao_menor(self):
        # O Acre tem mais horas sem energia que São Paulo e está mais longe do limite dele.
        t = tabela(estado(JANELA, "AC", dec=24, limite=40), estado(JANELA, "SP", dec=6, limite=8), estado(JANELA, "BA", dec=9, limite=12), estado(JANELA, "PI", dec=11, limite=10))
        p = distribuicao.dec_do_limite(distribuicao.por_estado(t, JANELA))
        self.assertEqual(list(p.items()), [("PI", 110), ("BA", 75), ("SP", 75), ("AC", 60)])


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


if __name__ == "__main__":
    unittest.main()
