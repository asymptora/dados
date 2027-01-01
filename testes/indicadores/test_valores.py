"""As conferências de valor: o que elas seguram e o que deixam passar."""

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from indicadores import dia, leitura, montar, pagina, preco, valores

LIMITES = pd.DataFrame({"piso": {2026: 57.31, 2027: 46.32}, "teto_estrutural": {2026: 785.27, 2027: 823.09}, "teto_horario": {2026: 1611.04, 2027: 1688.63}})
TRINTA = {"inicio": "2026-12-05", "fim": "2027-01-03"}


def arquivo(indicadores=None, graficos=None, tabelas=None) -> dict:
    return {"pagina": "teste", "indicadores": indicadores or {}, "graficos": graficos or {}, "tabelas": tabelas or {}}


def um(unidade: str, valor, periodo=TRINTA) -> dict:
    return {"unidade": unidade, "valor": valor, "periodo": periodo}


def series(unidade: str, periodo=TRINTA, **s) -> dict:
    return {"unidade": unidade, "periodo": periodo, "eixo": [f"{i}h" for i in range(len(next(iter(s.values()))))], "series": [{"id": k, "rotulo": k, "valores": v} for k, v in s.items()]}


class Regras(unittest.TestCase):
    def regras(self, a: dict) -> list[tuple[str, str, str]]:
        return [(x.item, x.regra, x.valor) for x in valores.conferir(a, LIMITES)]

    def test_parcela_fora_de_0_a_100(self):
        for unidade in ("% das horas", "% da geração possível", "% do corte", "% dos consumidores"):
            self.assertEqual(self.regras(arquivo({"x": um(unidade, 100.0)})), [])
            self.assertEqual(self.regras(arquivo({"x": um(unidade, 100.2)})), [("x", "parcela fora de 0 a 100%", f"100,2 {unidade}")])
            self.assertEqual(self.regras(arquivo({"x": um(unidade, -0.1)})), [("x", "parcela fora de 0 a 100%", f"-0,1 {unidade}")])

    def test_o_que_pode_passar_de_100(self):
        # A energia armazenada já chegou a 112,5% no Norte, e a afluência e o DEC não são parcelas.
        for unidade in ("%", "% da energia máxima", "% da MLT", "% do limite de DEC"):
            self.assertEqual(self.regras(arquivo({"x": um(unidade, 133)})), [], unidade)

    def test_parcela_numa_serie_e_numa_coluna(self):
        g = {"horas-no-piso": series("% das horas", horas=[50, None, 104.2])}
        t = {"por-estado": {"periodo": TRINTA, "colunas": [{"id": "uf"}, {"id": "acima", "unidade": "% dos consumidores"}], "linhas": [["MG", 12], ["SP", -3]]}}
        self.assertEqual(self.regras(arquivo(graficos=g, tabelas=t)), [
            ("horas-no-piso, horas, 2h", "parcela fora de 0 a 100%", "104,2 % das horas"),
            ("por-estado, acima, SP", "parcela fora de 0 a 100%", "-3 % dos consumidores"),
        ])

    def test_carga_liquida_negativa(self):
        g = {"carga-e-carga-liquida": series("GW", carga=[70, -1], carga_liquida=[0, -0.4])}
        t = {"carga-liquida-7-dias": {"periodo": TRINTA, "colunas": [{"id": "data"}, {"id": "hora"}, {"id": "carga_liquida", "unidade": "MWmed"}], "linhas": [["2026-12-25", "10h", -5200.5]]}}
        self.assertEqual(self.regras(arquivo({"menor_carga_liquida": um("GW", -2)}, g, t)), [
            ("menor_carga_liquida", "carga líquida negativa", "-2 GW"),
            ("carga-e-carga-liquida, carga_liquida, 1h", "carga líquida negativa", "-0,4 GW"),
            ("carga-liquida-7-dias, carga_liquida, 2026-12-25", "carga líquida negativa", "-5.200,5 MWmed"),
        ])

    def test_pld_fora_do_piso_e_do_teto(self):
        # Na janela que cruza o ano, valem o menor piso e o maior teto dos dois.
        g = {"cmo-por-hora": series("R$/MWh", mediana=[0, 2000], pld=[46.32, 46.31])}
        self.assertEqual(self.regras(arquivo({"pld_medio": um("R$/MWh", 1700)}, g)), [
            ("pld_medio", "PLD fora do piso e do teto", "1.700 R$/MWh, com limites de 46,32 a 1.688,63"),
            ("cmo-por-hora, pld, 1h", "PLD fora do piso e do teto", "46,31 R$/MWh, com limites de 46,32 a 1.688,63"),
        ])
        so_2026 = {"inicio": "2026-12-25", "fim": "2026-12-25"}
        self.assertEqual(len(self.regras(arquivo({"pld_medio": um("R$/MWh", 50, so_2026)}))), 1)

    def test_sem_limite_no_ano_nao_ha_o_que_conferir(self):
        self.assertEqual(self.regras(arquivo({"pld_medio": um("R$/MWh", 5, {"inicio": "2028-01-01", "fim": "2028-01-30"})})), [])

    def test_valor_que_falta_nao_e_erro(self):
        self.assertEqual(self.regras(arquivo({"pld_medio": um("R$/MWh", None), "menor_carga_liquida": um("GW", None)})), [])

    def test_a_hora_do_pld_que_a_media_esconde(self):
        horas = pd.DataFrame([[57.31] * 23 + [12.0]], index=pd.DatetimeIndex(["2026-12-25"]), columns=leitura.HORAS)
        self.assertEqual([(a.item, a.valor) for a in valores.pld_por_hora({"SE": horas}, LIMITES)], [("PLD do SE, 25/12/2026, 23h", "12 R$/MWh, com limites de 57,31 a 1.611,04")])
        self.assertEqual(valores.pld_por_hora({"SE": horas.replace(12.0, 57.31)}, LIMITES), [])


class Repositorio(unittest.TestCase):
    """Com as séries do repositório: nenhuma página de hoje para, e uma errada não leva as outras."""

    def test_nenhum_valor_de_hoje_foge_das_regras(self):
        c = pagina.contexto(leitura.RAIZ, "abcdef1", "2027-01-01T13:12:00-03:00")
        limites = preco.limites_do_pld()
        for nome, funcao in montar.PAGINAS.items():
            self.assertEqual(valores.conferir(funcao(c), limites), [], nome)
        for p in sorted((leitura.RAIZ / "dias").glob("*.json")):
            self.assertEqual(valores.conferir(json.loads(p.read_text(encoding="utf-8")), limites), [], p.name)

    def montar(self, paginas: dict) -> tuple[list[str], list[str], str]:
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as erro:
            falhas = montar.montar(Path(pasta), commit="abcdef1", paginas=paginas)
            return falhas, sorted(p.name for p in Path(pasta).iterdir()), (Path(pasta) / "falhas.tsv").read_text(encoding="utf-8")

    def test_so_a_pagina_errada_fica_de_fora(self):
        def errada(c):
            a = montar.PAGINAS["hidrologia"](c)
            a["indicadores"]["menor_carga_liquida"] = um("GW", -2)
            return a

        falhas, gravados, registro = self.montar({"operacao": errada, "hidrologia": montar.PAGINAS["hidrologia"]})
        self.assertEqual((falhas, gravados), (["operacao"], ["falhas.tsv", "hidrologia.json"]))
        self.assertEqual(registro, "pagina\tregra\tvalor\noperacao\tcarga líquida negativa\tmenor_carga_liquida: -2 GW\n")

    def test_o_erro_no_calculo_tambem_vai_para_o_registro(self):
        def quebra(c):
            raise KeyError("x")

        self.assertEqual(self.montar({"preco": quebra})[2], "pagina\tregra\tvalor\npreco\terro no cálculo\tKeyError: 'x'\n")

    def test_sem_falha_o_registro_sai_vazio(self):
        self.assertEqual(self.montar({"hidrologia": montar.PAGINAS["hidrologia"]})[2], "pagina\tregra\tvalor\n")


class DiaSegurado(unittest.TestCase):
    """Com a carga que o ONS publicou em 28/12/2026, 25/12 não fecha, e o motivo fica escrito."""

    def raiz(self, pasta: str) -> Path:
        raiz = Path(pasta, "dados")
        shutil.copytree(leitura.RAIZ, raiz, symlinks=True, ignore=lambda d, n: [x for x in n if x in (".git", ".bruto", ".bruto-aneel", "__pycache__")])
        for arq in (raiz / "dias").glob("*.json"):
            if arq.stem >= "2026-12-25":
                arq.unlink()
        return raiz

    def test_a_carga_que_nao_fecha_com_a_geracao(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = self.raiz(pasta)
            q = raiz / "qualidade" / "2026.csv"
            antes = q.read_text(encoding="utf-8")
            marca = next(l for l in antes.splitlines() if ",carga e geracao," in l)
            q.write_text(antes.replace(marca, marca.rsplit(",", 1)[0] + ","), encoding="utf-8")
            agora = datetime(2026, 12, 28, 13, 15, tzinfo=montar.BRASILIA)
            self.assertNotIn("2026-12-25.json", [p.name for p in dia.fechar(raiz, "abcdef1", agora)])
            c = pagina.contexto(raiz, "abcdef1", agora.isoformat())
            self.assertEqual([tuple(x) for x in dia.segurados(c)][:1], [("SIN em 25/12/2026", "carga e geração não fecham", "49.170 MWmed numa hora, com limite de 5.000")])

    def test_um_valor_impossivel_nao_fecha_o_dia(self):
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stderr(io.StringIO()) as erro:
            raiz = self.raiz(pasta)
            limites = raiz / "referencias" / "limites-pld.csv"
            limites.write_text(limites.read_text(encoding="utf-8").replace("2026,57.31,", "2026,60.00,"), encoding="utf-8")
            agora = datetime(2026, 12, 29, 13, 15, tzinfo=montar.BRASILIA)
            self.assertEqual(dia.fechar(raiz, "abcdef1", agora), [])
            self.assertIn("2026-12-26 não fecha: PLD fora do piso e do teto", erro.getvalue())


if __name__ == "__main__":
    unittest.main()
