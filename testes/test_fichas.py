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



_CABECALHO = [
    "# Asymptora, asymptora/dados: PLD horário por submercado",
    "# Fonte: CCEE, PLD horário (https://exemplo/pld)",
    "# Licença: CC BY 4.0, de teste",
    "# Atribuição: Fonte: CCEE, de teste",
    "# Método: primeira linha do método.",
    "# Método: segunda linha do método.",
    "# Valores sujeitos a revisão pela fonte.",
    "# Estado: estado/ccee.json (de teste)",
    "# Horário: Brasília (UTC-03:00); de teste.",
    "instante,submercado,pld_rs_mwh",
    "2026-01-01T00:00-03:00,N,1.00",
]


class FichasDoCsv(unittest.TestCase):
    """As fichas da ANEEL e da CCEE saem do cabeçalho do CSV mais recente."""

    def setUp(self):
        import tempfile
        from pathlib import Path

        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)
        self.pasta = self.raiz / "series" / "ccee" / "pld-horario"
        self.pasta.mkdir(parents=True)
        (self.pasta / "2025.csv").write_text("\n".join(_CABECALHO).replace("primeira", "antiga") + "\n", encoding="utf-8")
        (self.pasta / "2026.csv").write_text("\n".join(_CABECALHO) + "\n", encoding="utf-8")
        from coletor import fichas

        self.fichas = fichas
        self.serie = next(x for x in fichas.SERIES_CSV if x.pasta == "series/ccee/pld-horario")

    def tearDown(self):
        self._tmp.cleanup()

    def test_ficha_traz_o_cabecalho_do_ano_mais_recente(self):
        texto = self.fichas.ficha_csv(self.raiz, self.serie)
        self.assertTrue(texto.startswith("# PLD horário por submercado\n"))
        for trecho in ("CCEE, PLD horário (https://exemplo/pld)", "CC BY 4.0, de teste.", "Atribuição: Fonte: CCEE, de teste",
                       "- primeira linha do método.\n- segunda linha do método.", "estado/ccee.json (de teste)",
                       "Horário: Brasília (UTC-03:00); de teste.", "Valores sujeitos a revisão pela fonte.", "sem Parquet"):
            with self.subTest(trecho=trecho):
                self.assertIn(trecho, texto)
        self.assertNotIn("antiga", texto)
        for coluna in ("instante", "submercado", "pld_rs_mwh"):
            self.assertIn(f"| `{coluna}` | {dict(self.serie.descricoes)[coluna]} |", texto)

    def test_coluna_sem_descricao_e_erro(self):
        (self.pasta / "2026.csv").write_text("\n".join(_CABECALHO).replace("pld_rs_mwh", "pld_rs_mwh,nova") + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "nova"):
            self.fichas.ficha_csv(self.raiz, self.serie)

    def test_cabecalho_sem_licenca_e_erro(self):
        (self.pasta / "2026.csv").write_text("\n".join(l for l in _CABECALHO if "Licença" not in l) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "licença"):
            self.fichas.ficha_csv(self.raiz, self.serie)

    def test_conferir_cobre_as_tres_pastas(self):
        from coletor import distribuicao

        for serie, colunas in ((0, distribuicao.COL_CONTINUIDADE), (1, distribuicao.COL_GD)):
            pasta = self.raiz / self.fichas.SERIES_CSV[serie].pasta
            pasta.mkdir(parents=True)
            cab = [l for l in _CABECALHO[:-2] if "Estado" not in l]
            (pasta / "2026.csv").write_text("\n".join(cab + [",".join(colunas)]) + "\n", encoding="utf-8")
        pastas = {s.pasta for s in self.fichas.SERIES_CSV}
        self.assertEqual(len(pastas), 3)
        self.assertLessEqual(pastas, set(self.fichas.desatualizadas(self.raiz)))
        self.fichas.gerar(self.raiz)
        self.assertEqual(self.fichas.desatualizadas(self.raiz), [])
        (self.pasta / "2026.csv").write_text("\n".join(_CABECALHO).replace("segunda", "outra") + "\n", encoding="utf-8")
        self.assertEqual(self.fichas.desatualizadas(self.raiz), ["series/ccee/pld-horario"], "o CSV mudou, a ficha ficou para trás")

    def test_descricoes_cobrem_as_colunas_dos_coletores(self):
        from coletor import ccee, distribuicao

        por_pasta = {s.pasta: [c for c, _ in s.descricoes] for s in self.fichas.SERIES_CSV}
        self.assertEqual(por_pasta["series/aneel/continuidade-uf"], distribuicao.COL_CONTINUIDADE)
        self.assertEqual(por_pasta["series/aneel/gd-uf-fonte"], distribuicao.COL_GD)
        self.assertEqual(por_pasta["series/ccee/pld-horario"], ccee.COLUNAS)


if __name__ == "__main__":
    unittest.main()
