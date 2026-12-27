"""coletor/refazer.py: as séries de novo, a partir dos originais guardados."""

import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from coletor import fontes as f
from coletor import refazer, saida
from coletor import series as s
from coletor.coleta import coletar
from coletor.esquema import ErroDeEsquema
from testes.test_revisoes import Fonte, _cortes, _dias


class Refazer(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        fonte, quando = Fonte(), datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
        for ano, mes in ((2025, 12), (2026, 11)):
            fonte.publicar(f.CORTE_EOLICA, f"CORTE_{ano}_{mes}.parquet", _cortes({d: 100 for d in _dias(date(ano, mes, 1), date(ano, mes, 9))}), quando)
        coletar(self.raiz, datetime(2026, 12, 25, 16, 10, tzinfo=timezone.utc), somente=(f.CORTE_EOLICA.id,), obter=fonte.obter, listar=fonte.listar)
        self.originais = self.raiz / ".bruto/dados-2026-12"

    def refazer(self):
        return refazer.refazer(self.raiz, self.originais, (f.CORTE_EOLICA.id,))

    def series(self) -> dict[str, str]:
        return {str(p.relative_to(self.raiz)): p.read_text(encoding="utf-8") for p in sorted((self.raiz / "series").rglob("*.csv"))}

    def test_os_mesmos_originais_dao_as_mesmas_series(self):
        antes = self.series()
        self.assertEqual(self.refazer(), ([], []))
        self.assertEqual(self.series(), antes)

    def test_refaz_o_que_mudou_e_so_nesta_fonte(self):
        certas = saida.ler(self.raiz, s.CORTES_HORARIO, 2026)
        solar = dict(certas[0], fonte="solar", energia_nao_gerada_mwh=7.0, energia_nao_gerada_final_mwh=7.0)
        saida.gravar(self.raiz, s.CORTES_HORARIO, 2026, [dict(l, energia_nao_gerada_final_mwh=None) for l in certas] + [solar])
        gravados, _ = self.refazer()
        self.assertEqual([p.relative_to(self.raiz).as_posix() for p in gravados], ["series/ons/cortes-horario/2026/2026-11.csv"])
        self.assertCountEqual(saida.ler(self.raiz, s.CORTES_HORARIO, 2026), certas + [solar])

    def test_original_que_falta_nao_muda_nada(self):
        antes = self.series()
        next(self.originais.glob("CORTE_2026_11*")).unlink()
        with self.assertRaises(FileNotFoundError):
            self.refazer()
        self.assertEqual(self.series(), antes)

    def test_hash_diferente_e_informado_e_numero_de_linhas_e_erro(self):
        manif = self.raiz / "manifesto/ons" / f"{f.CORTE_EOLICA.id}.json"
        dados = json.loads(manif.read_text(encoding="utf-8"))
        entrada = dados["arquivos"]["CORTE_2026_11.parquet"]
        entrada["sha256"] = "0" * 64
        manif.write_text(json.dumps(dados), encoding="utf-8")
        self.assertEqual(self.refazer(), ([], [entrada["anexo"]]))
        entrada["linhas"] += 1
        manif.write_text(json.dumps(dados), encoding="utf-8")
        with self.assertRaisesRegex(ErroDeEsquema, "o manifesto diz"):
            self.refazer()


if __name__ == "__main__":
    unittest.main()
