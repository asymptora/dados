"""Os blocos do arquivo de página, contra esquemas/."""

import json
import math
import unittest
from datetime import date

from indicadores import leitura, pagina
from testes.test_esquemas import definicao

UM_DIA = pagina.periodo(date(2026, 12, 23))
BASE = ("GW", UM_DIA, "calculado", "ONS", "carga-liquida")


def ctx(conjuntos=(), dia=None) -> pagina.Contexto:
    return pagina.Contexto(leitura.RAIZ, "abcdef1", "2026-12-26T22:30:00-03:00", tuple(conjuntos), {"ultima": "2026-12-26T21:39:59-03:00", "proxima": "2026-12-27T13:07:00-03:00"}, dia)


def conjunto(nome: str, completo: str | None, **k) -> dict:
    return {"fonte": "ONS", "conjunto": nome, "situacao": "em_dia", "motivo": None, "esperado_ate": completo, "cobre_ate": completo, "ultimo_completo": completo, "verificado_em": "x", "tentativas": 1} | k


class Blocos(unittest.TestCase):
    def test_numero(self):
        self.assertEqual([pagina.numero(v) for v in (1.23456789, math.nan, None, 156, -0.0000001)], [1.234568, None, None, 156, 0.0])
        self.assertEqual(math.copysign(1, pagina.numero(-0.0000001)), 1, "zero sem sinal")
        self.assertIsInstance(pagina.numero(156), int)
        with self.assertRaises(ValueError):
            pagina.numero(math.inf)

    def test_periodo_conta_os_dois_extremos(self):
        self.assertEqual(pagina.periodo(date(2026, 12, 23), 30), {"inicio": "2026-11-24", "fim": "2026-12-23"})

    def test_indicador_com_e_sem_valor(self):
        self.assertEqual(definicao("indicador", pagina.indicador(1.5, *BASE)), [])
        vazio = pagina.indicador(math.nan, *BASE, recorte="SIN")
        self.assertEqual((vazio["valor"], vazio["motivo"]), (None, pagina.SEM_DADO))
        self.assertEqual(definicao("indicador", vazio), [])

    def test_referencia_traz_a_posicao(self):
        r = pagina.referencia("mesma janela, 2021 a 2024", 25, [10, 20, 30, 40])
        self.assertEqual(r["posicao"], {"situacao": "dentro", "percentil": 50})
        self.assertEqual(definicao("indicador", pagina.indicador(25, *BASE, referencia=r)), [])
        vazia = pagina.referencia("mesma janela, 2021 a 2024", 25, [10, None, None, None], aviso="base diferente")
        self.assertEqual((vazia["mediana"], vazia["amostra"], vazia["aviso"]), (None, None, "base diferente"))
        self.assertEqual(definicao("indicador", pagina.indicador(25, *BASE, referencia=vazia)), [])

    def test_serie_e_grafico(self):
        self.assertNotIn("motivo", pagina.serie("a", "a", [1, None]))
        self.assertIn("motivo", pagina.serie("a", "a", [None, math.nan]))
        with self.assertRaises(ValueError):
            pagina.grafico(*BASE, ["0h", "1h"], [pagina.serie("a", "a", [1])])

    def test_dia_da_pagina_e_o_ultimo_completo_em_todos(self):
        conjuntos = [conjunto("a", "2026-12-25"), conjunto("b", "2026-12-23"), conjunto("c", "2026-12-20")]
        self.assertEqual(ctx(conjuntos).dia_da_pagina(["a", "b"]), date(2026, 12, 23))
        self.assertEqual(ctx(conjuntos, date(2026, 1, 5)).dia_da_pagina(["a", "b"]), date(2026, 1, 5))
        with self.assertRaisesRegex(ValueError, "sem dia completo: d"):
            ctx([*conjuntos, conjunto("d", None)]).dia_da_pagina(["a", "d"])
        with self.assertRaisesRegex(ValueError, "sem z"):
            ctx(conjuntos).situacao(["z"])

    def test_situacao_leva_os_horarios_e_nada_interno(self):
        horarios = ["2026-12-26T13:07:40-03:00"]
        s = ctx([conjunto("a", "2026-12-23", situacao="fora_do_ar", motivo="sem resposta", tentativas_em=horarios)]).situacao(["a"])
        self.assertEqual(s[0]["tentativas_em"], horarios)
        self.assertNotIn("verificado_em", s[0])
        self.assertEqual(definicao("situacao_do_conjunto", s[0]), [])

    def test_texto_volta_igual(self):
        o = {"a": [1, 2.5, None], "b": [{"c": ["x", "y"]}], "d": []}
        self.assertEqual(json.loads(pagina.texto(o)), o)
        self.assertIn('"a": [1, 2.5, null]', pagina.texto(o))
        with self.assertRaises(ValueError):
            pagina.texto({"a": math.nan})


if __name__ == "__main__":
    unittest.main()
