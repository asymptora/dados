"""Valores mais recentes: contas do dia, conjunto que segura o valor e textos das lacunas."""

import json
import math
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import pandas as pd

from indicadores import leitura, pagina, recentes

VISTO, CORRIGIDO = "2026-12-26T16:44:06-03:00", "2026-12-28T13:09:00-03:00"
VAZIO = float("nan")


def horas(valores: dict[str, list[float]], dia="2026-12-25", coluna="subsistema") -> pd.DataFrame:
    linhas = [(pd.Timestamp(dia), h, sub, v) for sub, vs in valores.items() for h, v in enumerate(vs)]
    return pd.DataFrame(linhas, columns=["dia", "hora", coluna, "valor"])


def marcas(*linhas) -> pd.DataFrame:
    """(data, conjunto, grandeza, situacao, motivo, valor, referencia, resolvido_em)"""
    t = pd.DataFrame(linhas, columns=["data", "conjunto", "grandeza", "situacao", "motivo", "valor", "referencia", "resolvido_em"])
    return t.assign(data=pd.to_datetime(t["data"]), detectado_em=VISTO)


def conjunto(nome, completo, fonte="ONS", situacao="em_dia") -> dict:
    return {"fonte": fonte, "conjunto": nome, "situacao": situacao, "ultimo_completo": completo}


CMO, GERACAO = "cmo-semi-horario", "geracao-usina-2"
CONJUNTOS = [conjunto(CMO, "2026-12-25"), conjunto("curva-carga", "2026-12-25"), conjunto(GERACAO, "2026-12-23"), conjunto(recentes.SOLAR, "2026-12-25"), conjunto("pld_horario", "2026-12-26", "CCEE")]


def sem_cmo(dia, subs=recentes.SUBMERCADOS, resolvido=None):
    return [(dia, CMO, f"cmo {s}", "ausente", "sem dados", VAZIO, 40.0 + i, resolvido) for i, s in enumerate(subs)]


class Contas(unittest.TestCase):
    dia = date(2026, 12, 25)

    def test_media_das_24_horas(self):
        self.assertEqual(recentes.media_do_dia(horas({"SE": list(range(24))}), "valor", self.dia, ["SE"]), 11.5)
        self.assertEqual(recentes.media_do_dia(horas({"SE": [1] * 24}, coluna="submercado"), "valor", self.dia, ["SE"]), 1)

    def test_soma_os_subsistemas_antes_da_media(self):
        t = horas({"SE": [10] * 24, "N": [2] * 24, "S": [100] * 24})
        self.assertEqual(recentes.media_do_dia(t, "valor", self.dia, ["SE", "N"]), 12)

    def test_hora_que_falta_nao_vira_media(self):
        self.assertIsNone(recentes.media_do_dia(horas({"SE": [1] * 23}), "valor", self.dia, ["SE"]))
        self.assertIsNone(recentes.media_do_dia(horas({"SE": [1] * 24}), "valor", self.dia, ["SE", "N"]))
        self.assertIsNone(recentes.media_do_dia(horas({"SE": [1] * 24}), "valor", date(2026, 12, 26), ["SE"]))

    def test_corte(self):
        def cortes(*valores):
            return pd.DataFrame({"dia": pd.Timestamp(self.dia), "energia_nao_gerada_final_mwh": list(valores), "energia_nao_gerada_mwh": 9e9})

        self.assertEqual(recentes.corte_do_dia(cortes(1500.0, 500.0), self.dia), 2)
        self.assertEqual(recentes.corte_do_dia(cortes(1500.0), date(2026, 12, 24)), 0)
        self.assertIsNone(recentes.corte_do_dia(cortes(1500.0, VAZIO), self.dia))

    def test_dec_pesa_os_consumidores(self):
        t = pd.DataFrame({"periodo": ["2025-08/2026-07"] * 2 + ["2026-07"], "meses": [12, 12, 1], "consumidores": [3, 1, 100], "dec_horas": [8.0, 12.0, 50.0]})
        self.assertEqual(recentes.dec_do_brasil(t, "2026-07"), 9)
        self.assertIsNone(recentes.dec_do_brasil(t, "2026-08"))
        self.assertIsNone(recentes.dec_do_brasil(t.assign(meses=[12, 11, 1]), "2026-07"))

    def test_conjunto_que_segura_o_valor(self):
        eolica, solar = conjunto("a", "2026-12-25"), conjunto("b", "2026-12-24", situacao="incompleto")
        self.assertEqual(recentes._mais_atrasado([eolica, solar]), solar)
        self.assertEqual(recentes._mais_atrasado([eolica, solar | {"ultimo_completo": "2026-12-25"}])["conjunto"], "b")
        self.assertEqual(recentes._mais_atrasado([eolica, solar | {"ultimo_completo": "2026-12-25", "situacao": "em_dia"}]), eolica)


class Lacunas(unittest.TestCase):
    def uma(self, *linhas, dia=date(2026, 12, 26)):
        achadas = recentes.lacunas(marcas(*linhas), CONJUNTOS, dia)
        self.assertEqual(len(achadas), 1)
        return achadas[0]

    def test_conjunto_inteiro(self):
        l = self.uma(*sem_cmo("2026-12-06"))
        self.assertEqual((l["situacao"], l["aconteceu"], l["fizemos"]), ("ausente", "O ONS não publicou o CMO nos quatro submercados.", "Lacuna nos gráficos, sem estimativa."))
        self.assertEqual((l["data"], l["fonte"], l["detectado_em"], l["resolvido_em"]), ("2026-12-06", "ONS", VISTO, None))

    def test_parte_dos_submercados(self):
        self.assertEqual(self.uma(*sem_cmo("2026-12-06", ["N", "SE"]))["aconteceu"], "O ONS não publicou o CMO no SE/CO e no N.")

    def test_fonte_feminina(self):
        self.assertEqual(self.uma(("2026-12-06", "pld_horario", "pld S", "ausente", "sem dados", VAZIO, 60.0, None))["aconteceu"], "A CCEE não publicou o PLD no S.")

    def test_dia_incompleto_depois_do_ultimo_completo(self):
        l = self.uma(
            ("2026-12-24", GERACAO, "geracao termica", "parcial", "valor baixo", 1957.456, 8763.274, None),
            ("2026-12-24", GERACAO, "geracao nuclear", "ausente", "sem dados", VAZIO, 1993.2, None),
        )
        self.assertEqual(l["situacao"], "parcial")
        self.assertEqual(l["aconteceu"], "O ONS publicou o dia sem a geração nuclear e com a geração térmica em 1.957 MWmed, contra mediana de 8.763 nos dias vizinhos.")
        self.assertEqual(l["fizemos"], "Mantivemos 23/12 como último dia completo.")

    def test_outros_motivos(self):
        for linha, frase in {
            (GERACAO, "geracao eolica NE", "parcial", "faltam horas", 20, 24): "com a geração eólica no NE em 20 das 24 horas",
            (GERACAO, "geracao solar NE", "suspeito", "valor negativo", -0.156, 0): "com a geração solar no NE em -0,156, abaixo do limite de 0 da nossa conferência",
            (CMO, "cmo N", "suspeito", "acima do máximo", 27472.44, 10000): "com o CMO no N em 27.472, acima do limite de 10.000 da nossa conferência",
            (recentes.SOLAR, "cortes finais solar NE", "parcial", "a fonte deixou o valor vazio", 8, 16): "com o corte final solar no NE vazio em 8 de 16 linhas",
            (GERACAO, "geracao solar NE", "suspeito", "acima do pico dos dias vizinhos", 65000.2, 7010.4): "com a geração solar no NE em 65.000 MWmed numa hora, contra pico de 7.010 nos dias vizinhos",
            ("curva-carga", "carga e geracao", "parcial", "não fecham", 49186.5, 5000): "com diferença de até 49.186 MWmed numa hora entre a carga e a geração",
            (GERACAO, "geracao nuclear", "suspeito", "motivo novo", 1, 2): "com a geração nuclear: motivo novo",
        }.items():
            with self.subTest(linha):
                self.assertEqual(self.uma(("2026-12-10", *linha, None))["aconteceu"], f"O ONS publicou o dia {frase}.")

    def test_mes_sem_arquivo(self):
        l = self.uma(("2026-12-01", recentes.SOLAR, "cortes solar", "ausente", "sem o arquivo do mês", VAZIO, VAZIO, None))
        self.assertEqual(l["aconteceu"], "O ONS não publicou o arquivo do mês com o corte solar.")

    def test_o_que_fizemos(self):
        self.assertEqual(recentes.fizemos("2026-12-10", "suspeito", None, "2026-12-25"), "Mantivemos o valor da fonte, com a marca de suspeito.")
        trocado = "Mantivemos o valor da fonte, com a marca de suspeito. Nas médias e nas faixas, usamos os valores vizinhos."
        self.assertEqual(recentes.fizemos("2026-12-10", "suspeito", None, "2026-12-25", ["cmo N", "cmo SE"]), trocado)
        self.assertNotEqual(recentes.fizemos("2026-12-10", "suspeito", None, "2026-12-25", ["cortes solar NE"]), trocado)
        self.assertEqual(recentes.fizemos("2026-12-10", "parcial", None, "2026-12-25"), "Mantivemos o valor da fonte, com a marca de parcial, sem estimativa.")
        self.assertEqual(recentes.fizemos("2026-12-25", "ausente", None, "2026-12-25"), "Lacuna nos gráficos, sem estimativa.")

    def test_so_resolve_quando_a_fonte_corrige_tudo(self):
        self.assertEqual(self.uma(*sem_cmo("2026-12-06", resolvido=CORRIGIDO))["fizemos"], "Usamos o dado corrigido pela fonte, desde 28/12.")
        self.assertIsNone(self.uma(*sem_cmo("2026-12-06", ["SE"], CORRIGIDO), *sem_cmo("2026-12-06", ["N"]))["resolvido_em"])

    def test_janela_de_30_dias_da_mais_nova_para_a_mais_antiga(self):
        q = marcas(*sem_cmo("2026-11-26"), *sem_cmo("2026-11-27"), *sem_cmo("2026-12-26"), *sem_cmo("2026-12-27"))
        self.assertEqual([l["data"] for l in recentes.lacunas(q, CONJUNTOS, date(2026, 12, 26))], ["2026-12-26", "2026-11-27"])

    def test_conta_da_asymptora_nao_e_falha_da_fonte(self):
        q = marcas(("2026-12-10", recentes.SOLAR, "cortes pela regra atual solar NE", "suspeito", "valor negativo", -1.0, 0, None))
        self.assertEqual(recentes.lacunas(q, CONJUNTOS, date(2026, 12, 26)), [])

    def test_toda_marca_do_repositorio_tem_nome_para_a_tela(self):
        for g in leitura.qualidade().grandeza.unique():
            if not g.startswith(recentes.DA_ASYMPTORA):
                self.assertIn(recentes._separa(g)[0], recentes.GRANDEZAS)


class Atualizacao(unittest.TestCase):
    def gravar(self, raiz: Path, nome: str, **campos):
        (raiz / nome).parent.mkdir(parents=True, exist_ok=True)
        (raiz / nome).write_text(json.dumps(campos), encoding="utf-8")

    def test_hora_do_arquivo_que_traz_o_ultimo_dado(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            # O arquivo de 2018 foi republicado depois, mas não é ele que traz o último dado.
            self.gravar(raiz, "manifesto/ons/curva-carga.json", arquivos={"2018": {"cobre_ate": "2018-12-31", "coletado_em": "2026-12-30T13:07:00-03:00"}, "2026": {"cobre_ate": "2026-12-28", "coletado_em": "2026-12-29T21:38:00-03:00"}, "vazio": {"cobre_ate": None, "coletado_em": "2026-12-30T13:08:00-03:00"}})
            # Na virada do ano, o PLD de amanhã já está no arquivo novo.
            self.gravar(raiz, "estado/ccee.json", cobre_ate="2027-01-01", arquivos={"pld_horario_2026": {"coletado_em": "2026-12-31T13:07:00-03:00"}, "pld_horario_2027": {"coletado_em": "2026-12-31T21:39:00-03:00"}})
            self.gravar(raiz, "estado/distribuicao.json", arquivos={"empreendimento-geracao-distribuida.parquet": {"coletado_em": "2026-12-27T13:30:00-03:00"}, "indicadores-continuidade-coletivos-2020-2029.parquet": {"coletado_em": "2026-12-20T09:00:00-03:00"}, "indicadores-continuidade-coletivos-limite.csv": {"coletado_em": "2026-12-28T13:30:00-03:00"}})
            horas = [recentes.atualizado_em(raiz, *c) for c in (("ONS", "curva-carga"), ("CCEE", "pld_horario"), ("ANEEL", recentes.DEC))]
        self.assertEqual(horas, ["2026-12-29T21:38:00-03:00", "2026-12-31T21:39:00-03:00", "2026-12-20T09:00:00-03:00"])

    def test_toda_serie_do_repositorio_tem_hora(self):
        ctx = pagina.contexto(leitura.RAIZ, "abcdef1", "2026-12-30T12:00:00-03:00")
        o = recentes.montar(ctx)
        self.assertEqual(o["versao_do_esquema"], "1.1")
        for s in o["series"]:
            self.assertLessEqual(s["atualizado_em"], ctx.verificacao["ultima"], s["id"])


class Arquivo(unittest.TestCase):
    def test_ano_sem_nenhuma_falha_nao_tem_tabela_e_a_pagina_sai(self):
        ctx = pagina.contexto(leitura.RAIZ, "abcdef1", "2027-03-02T13:08:00-03:00")
        adiante = [s | {"dado_ate": "2027-03-01"} if len(s["dado_ate"]) == 10 else s for s in recentes._series(ctx)]
        with mock.patch.object(recentes, "_series", return_value=adiante):
            o = recentes.montar(ctx)
        self.assertEqual((o["dia"], o["lacunas"]), ("2027-03-01", []))

    def test_series_do_repositorio(self):
        ctx = pagina.contexto(leitura.RAIZ, "abcdef1", "2026-12-27T10:00:00-03:00", date(2024, 2, 29))
        o = recentes.montar(ctx)
        completos = {c["conjunto"]: c["ultimo_completo"] for c in ctx.conjuntos}
        # O dia pedido na montagem não vale: a página é a de hoje.
        self.assertEqual(o["dia"], max(d for d in completos.values() if len(d) == 10))
        self.assertEqual(len(o["situacao"]), len(ctx.conjuntos))
        for s in o["series"]:
            with self.subTest(s["id"]):
                self.assertLessEqual(s["dado_ate"], completos[s["conjunto"]])
                self.assertTrue(s["valor"] is None or math.isfinite(s["valor"]))


if __name__ == "__main__":
    unittest.main()
