"""Séries estendidas até uma data futura, para ver as páginas antes do dia."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from indicadores import futuro, leitura, montar, pagina
from testes.test_esquemas import ESQUEMAS, desencontros, erros

CMO = ["# Fonte: ONS", "instante,subsistema,cmo_rs_mwh,meias_horas,qualidade"]
PLD = ["# Fonte: CCEE", "instante,submercado,pld_rs_mwh,qualidade"]


def conjunto(nome: str, ate: str, fonte: str = "ONS") -> dict:
    return {"fonte": fonte, "conjunto": nome, "situacao": "em_dia", "motivo": None, "esperado_ate": ate, "cobre_ate": ate, "ultimo_completo": ate}


class Estender(unittest.TestCase):
    """Uma hora por dia, de 20 a 30/12/2026, com o valor igual ao dia do mês."""

    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz, self.destino = Path(pasta.name, "dados"), Path(pasta.name, "futuro")
        dias = [d for d in range(20, 31) if d != 25]  # 25/12 não tem CMO
        self.grava("series/ons/cmo-horario/2026/2026-12.csv", CMO + [f"2026-12-{d}T00:00-03:00,SE,{d},2,{'parcial' if d == 30 else 'completo'}" for d in dias])
        self.grava("series/ccee/pld-horario/2026/2026-12.csv", PLD + [f"2026-12-{d}T00:00-03:00,SE,{57.31 if d % 2 else 100},completo" for d in range(20, 31)])
        self.grava("series/aneel/gd-uf-fonte/2026.csv", ["periodo,uf", "2026-12,MG"])
        self.grava("referencias/limites-pld.csv", ["# atos", "ano,piso,teto_estrutural,teto_horario,ato,endereco", "2026,57.31,785.27,1611.04,ato,https://x", "2027,46.32,823.09,1688.63,ato,https://x"])
        self.grava("qualidade/2026.csv", ["# regra", "data,conjunto,grandeza,situacao,motivo,valor,referencia,detectado_em,resolvido_em"])
        conjuntos = [conjunto("cmo-semi-horario", "2026-12-30"), conjunto("pld_horario", "2026-12-30", "CCEE"), conjunto("gd", "2026-12", "ANEEL")]
        self.grava("estado/fontes.json", [json.dumps({"conjuntos": conjuntos})])
        self.grava("estado/coleta.json", [json.dumps({"conjuntos": {"cmo-semi-horario": {"cobre_ate": "2026-12-30", "esperado_ate": "2026-12-30", "em_dia": True}}})])

    def grava(self, nome: str, linhas: list[str]):
        arquivo = self.raiz / nome
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text("\n".join(linhas) + "\n", encoding="utf-8")

    def le(self, nome: str) -> list[str]:
        return [l for l in (self.destino / nome).read_text(encoding="utf-8").splitlines() if not l.startswith("#")]

    def estende(self, ate=date(2027, 1, 8), **opcoes):
        futuro.estender(self.raiz, self.destino, ate, **opcoes)

    def test_repete_a_linha_de_sete_dias_antes(self):
        self.estende()
        dezembro, janeiro = self.le("series/ons/cmo-horario/2026/2026-12.csv"), self.le("series/ons/cmo-horario/2027/2027-01.csv")
        self.assertEqual(dezembro[-1], "2026-12-31T00:00-03:00,SE,24,2,completo")
        self.assertEqual(janeiro[0], CMO[1])
        # 25/12 falta na fonte: 01/01 repete 18/12, que também falta aqui, e fica de fora.
        self.assertEqual([l.split(",")[0][:10] + "=" + l.split(",")[2] for l in janeiro[1:]], ["2027-01-02=26", "2027-01-03=27", "2027-01-04=28", "2027-01-05=29", "2027-01-06=30", "2027-01-07=24"])
        self.assertTrue((self.destino / "series/ons/cmo-horario/2027/2027-01.csv").read_text(encoding="utf-8").startswith("# Fonte: ONS\n"))

    def test_a_marca_de_um_dia_nao_passa_para_o_repetido(self):
        self.estende()
        self.assertTrue(self.le("series/ons/cmo-horario/2026/2026-12.csv")[-2].endswith("parcial"), "o dia da fonte não muda")
        self.assertTrue(all(l.endswith("completo") for l in self.le("series/ons/cmo-horario/2027/2027-01.csv")[1:]))

    def test_o_pld_no_piso_continua_no_piso_do_ano_novo(self):
        self.estende()
        janeiro = {l[8:10]: l.split(",")[2] for l in self.le("series/ccee/pld-horario/2027/2027-01.csv")[1:]}
        self.assertEqual((janeiro["01"], janeiro["02"]), ("46.32", "100"))

    def test_o_original_nao_muda_e_a_serie_mensal_fica_como_esta(self):
        antes = {p: p.read_bytes() for p in self.raiz.rglob("*") if p.is_file()}
        self.estende()
        self.assertEqual({p: p.read_bytes() for p in self.raiz.rglob("*") if p.is_file()}, antes)
        self.assertEqual(self.le("series/aneel/gd-uf-fonte/2026.csv"), ["periodo,uf", "2026-12,MG"])

    def test_o_estado_diz_ate_onde_a_serie_vai(self):
        self.estende()
        estado = {c["conjunto"]: c for c in json.loads((self.destino / "estado/fontes.json").read_text())["conjuntos"]}
        self.assertEqual([estado[c]["ultimo_completo"] for c in ("cmo-semi-horario", "pld_horario", "gd")], ["2027-01-08", "2027-01-08", "2026-12"])
        self.assertEqual(json.loads((self.destino / "estado/coleta.json").read_text())["conjuntos"]["cmo-semi-horario"]["cobre_ate"], "2027-01-08")

    def test_fonte_atrasada(self):
        self.estende(atrasada="cmo-semi-horario")
        self.assertEqual(self.le("series/ons/cmo-horario/2027/2027-01.csv")[-1][:10], "2027-01-05")
        self.assertEqual(self.le("series/ccee/pld-horario/2027/2027-01.csv")[-1][:10], "2027-01-08")
        estado = {c["conjunto"]: c for c in json.loads((self.destino / "estado/fontes.json").read_text())["conjuntos"]}["cmo-semi-horario"]
        self.assertEqual((estado["situacao"], estado["motivo"], estado["esperado_ate"], estado["cobre_ate"]), ("nao_publicou", "a fonte respondeu sem o dia 08/01/2027", "2027-01-08", "2027-01-05"))
        with self.assertRaisesRegex(ValueError, "conjunto desconhecido"):
            futuro.estender(self.raiz, self.destino.with_name("outro"), date(2027, 1, 8), atrasada="x")

    def test_dia_sem_cmo(self):
        self.estende(sem_cmo=date(2027, 1, 4))
        self.assertNotIn("2027-01-04", "".join(self.le("series/ons/cmo-horario/2027/2027-01.csv")))
        self.assertEqual([l.split(",")[:5] for l in self.le("qualidade/2027.csv")[1:]], [["2027-01-04", "cmo-semi-horario", f"cmo {s}", "ausente", "sem dados"] for s in ("N", "NE", "S", "SE")])

    def test_ano_sem_limite_do_pld_ganha_um_diferente(self):
        """Com o piso igual ao do ano anterior, a página que usasse o piso errado passaria no teste."""
        self.estende(date(2028, 2, 29))
        self.assertEqual(self.le("referencias/limites-pld.csv")[-1], "2028,50.95,905.40,1857.49,ato,https://x")

    def test_as_cenas_sao_as_proximas_de_cada_data(self):
        c = futuro.cenas(date(2026, 12, 29))
        self.assertEqual([str(c[n]["ate"]) for n in ("01/01", "10/01", "31/01", "28/02", "29/02", "01/03", "31/12")], ["2027-01-01", "2027-01-10", "2027-01-31", "2027-02-28", "2028-02-29", "2027-03-01", "2026-12-31"])
        self.assertEqual(futuro.cenas(date(2027, 1, 1))["01/01"]["ate"], date(2028, 1, 1))
        self.assertEqual(sorted(k for v in c.values() for k in v if k != "ate"), ["atrasada", "sem_cmo"])

    def test_recusa_data_passada_e_pasta_que_ja_existe(self):
        with self.assertRaisesRegex(ValueError, "depois do último dado"):
            self.estende(date(2026, 12, 30))
        self.destino.mkdir(exist_ok=True)
        with self.assertRaisesRegex(ValueError, "já existe"):
            self.estende()


class PaginasNoFuturo(unittest.TestCase):
    """Com as séries do repositório: toda página sai, e no formato, nas datas que costumam quebrar."""

    def test_as_datas_e_as_faltas(self):
        for nome, cena in futuro.cenas(futuro.ultimo_dado(leitura.RAIZ)).items():
            with self.subTest(nome), tempfile.TemporaryDirectory() as pasta:
                raiz = Path(pasta, "dados")
                futuro.estender(leitura.RAIZ, raiz, **cena)
                c = pagina.contexto(raiz, "abcdef1", f"{cena['ate']}T22:30:00-03:00")
                for pg, funcao in montar.PAGINAS.items():
                    o = funcao(c)
                    self.assertEqual(erros(ESQUEMAS[pg], o), [], pg)
                    self.assertEqual(desencontros(o), [], pg)
                    if pg in ("preco", "operacao", "hidrologia") and "atrasada" not in cena:
                        self.assertEqual(o["dia"], str(cena["ate"]), pg)


if __name__ == "__main__":
    unittest.main()
