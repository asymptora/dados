"""Fichas de dados: a descrição de cada coluna é a da série, quando ela tem uma."""

from __future__ import annotations

import unittest

from coletor import series as s
from coletor.fichas import ficha


def _linha(serie: s.Serie, coluna: str) -> str:
    return next(l for l in ficha(serie).splitlines() if l.startswith(f"| `{coluna}` |"))


class DescricaoPorSerie(unittest.TestCase):
    def test_descricao_da_serie_sobrepoe_a_geral(self):
        base = s.CARGA_HORARIA
        propria = s.Serie(
            base.slug, base.titulo, base.colunas, base.chaves, base.coluna_tempo, base.conjuntos,
            base.licenca, base.atribuicao, base.metodo, (("carga_mwmed", "Carga de teste"),),
        )
        self.assertIn("Carga de teste", _linha(propria, "carga_mwmed"))
        self.assertIn(s.DESCRICOES["carga_mwmed"], _linha(base, "carga_mwmed"))
        self.assertEqual(propria.descricao("instante"), s.DESCRICOES["instante"], "sem descrição própria, vale a geral")

    def test_toda_coluna_tem_descricao(self):
        for serie in s.SERIES:
            for coluna in serie.nomes():
                with self.subTest(serie=serie.slug, coluna=coluna):
                    self.assertTrue(serie.descricao(coluna))

    def test_so_quem_declara_sin_cita_sin(self):
        for serie in s.SERIES:
            if "subsistema" not in serie.nomes():
                continue
            declara = "subsistema" in dict(serie.descricoes)
            with self.subTest(serie=serie.slug):
                self.assertEqual("SIN" in _linha(serie, "subsistema"), declara)
        self.assertIn("SIN", _linha(s.CARGA_LIQUIDA_HORARIA, "subsistema"))
        self.assertNotIn("SIN", s.DESCRICOES["subsistema"])

    def test_origem_do_corte_e_do_intercambio_diferem(self):
        corte = s.CORTES_USINA_DIARIO.descricao("origem")
        intercambio = s.INTERCAMBIO_HORARIO.descricao("origem")
        self.assertNotEqual(corte, intercambio)
        self.assertIn("LOC", corte)
        self.assertNotIn("LOC", intercambio)
        self.assertIn("2026", intercambio)

    def test_sinal_do_intercambio_por_periodo(self):
        verificado = s.INTERCAMBIO_HORARIO.descricao("verificado_mwmed")
        self.assertIn("2023 a 2025", verificado)
        self.assertIn("negativo", verificado)
        self.assertIn("sempre positivo", verificado)

    def test_descricoes_nao_entram_no_cabecalho_dos_arquivos(self):
        from coletor import saida

        texto = "\n".join(saida.cabecalho(s.INTERCAMBIO_HORARIO))
        self.assertNotIn("pares fixos", texto)


if __name__ == "__main__":
    unittest.main()
