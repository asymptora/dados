"""A montagem dos arquivos de página, contra esquemas/."""

import contextlib
import io
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from indicadores import dia, hidrologia, leitura, montar, pagina, preco, recentes
from testes.test_esquemas import ESQUEMAS, desencontros, erros


class Piso(unittest.TestCase):
    limites = pd.DataFrame({"piso": {2025: 58.60, 2026: 57.31}})

    def test_um_ano(self):
        self.assertEqual(preco.linhas_do_piso(self.limites, date(2026, 1, 30)), [{"id": "piso", "rotulo": "piso do PLD", "valor": 57.31}])

    def test_virada_do_ano_traz_os_dois(self):
        linhas = preco.linhas_do_piso(self.limites, date(2026, 1, 29))
        self.assertEqual([(l["id"], l["rotulo"], l["valor"]) for l in linhas], [("piso", "piso do PLD em 2026", 57.31), ("piso_2025", "piso do PLD em 2025", 58.60)])

    def test_ano_sem_limite_nao_herda_o_anterior(self):
        self.assertEqual([l["id"] for l in preco.linhas_do_piso(self.limites, date(2027, 1, 5))], ["piso_2026"])
        self.assertEqual(preco.linhas_do_piso(self.limites, date(2027, 3, 5)), [])


class Paineis(unittest.TestCase):
    """Com as séries do repositório: o formato, e não os valores, que a fonte revisa."""

    def test_arquivos_dentro_do_formato(self):
        real = pagina.contexto(leitura.RAIZ, "abcdef1", "2026-12-26T22:30:00-03:00")
        # Hoje; a virada do ano, com dois pisos; e 29/02, com anos sem esse dia.
        for quando in (None, date(2026, 1, 10), date(2024, 2, 29)):
            c = pagina.Contexto(real.raiz, real.commit, real.gerado_em, real.conjuntos, real.verificacao, quando)
            for nome, funcao in montar.PAGINAS.items():
                with self.subTest(nome, dia=quando):
                    o = funcao(c)
                    self.assertEqual(erros(ESQUEMAS[nome], o), [])
                    self.assertEqual(desencontros(o), [])

    def test_a_afluencia_tem_12_meses_tambem_na_virada_do_ano(self):
        real = pagina.contexto(leitura.RAIZ, "abcdef1", "2026-12-26T22:30:00-03:00")
        for quando, inicio in ((date(2026, 1, 1), "2025-01-02"), (date(2026, 12, 25), "2025-12-26")):
            g = hidrologia.montar(pagina.Contexto(real.raiz, real.commit, real.gerado_em, real.conjuntos, real.verificacao, quando))["graficos"]["afluencia-no-ano"]
            self.assertEqual((g["periodo"], len(g["eixo"])), ({"inicio": inicio, "fim": str(quando)}, 365))
            for s in g["series"]:
                self.assertTrue(all(v is not None for v in s["valores"]), s["id"])

    def test_a_montagem_so_le_as_pastas_que_o_site_baixa(self):
        """Pasta nova nesta lista pede a mesma mudança em scripts/fetch-dados.sh, no asymptora/site, antes do merge aqui."""
        do_site = ("dias", "esquemas", "estado", "manifesto/ons", "qualidade", "referencias", "revisoes", "series")
        with tempfile.TemporaryDirectory() as pasta:
            raiz, destino = Path(pasta, "dados"), Path(pasta, "destino")
            for nome in do_site:
                (raiz / nome).parent.mkdir(parents=True, exist_ok=True)
                (raiz / nome).symlink_to(leitura.RAIZ / nome, target_is_directory=True)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(montar.montar(destino, raiz, commit="abcdef1"), [])

    def test_media_mediana_e_parcela_sao_conta_da_asymptora(self):
        """Publicado é o valor da fonte, sem cálculo nosso (esquemas/comum.schema.json)."""
        c = pagina.contexto(leitura.RAIZ, "abcdef1", "2026-12-26T22:30:00-03:00")
        visto = {}
        for nome, o in {"preco": preco.montar(c), "hidrologia": hidrologia.montar(c), "dia": dia.montar(c, dia.carregar(c.raiz), date(2026, 12, 26))}.items():
            visto |= {(nome, item): b["etiqueta"] for grupo in ("indicadores", "graficos") for item, b in o[grupo].items()}
        visto |= {("recentes", s["id"]): s["etiqueta"] for s in recentes.montar(c)["series"]}
        nossas = [
            *(("preco", n) for n in ("pld_medio", "horas_no_piso", "cmo-por-hora", "horas-no-piso-por-mes", "cmo-submercado-n", "cmo-12-meses-n", "mapa-de-calor-n")),
            *(("hidrologia", n) for n in ("armazenamento-sin", "armazenamento-ne")),
            *(("dia", n) for n in ("pld_medio", "horas_no_piso", "carga_media", "cmo-e-pld")),
            *(("recentes", n) for n in ("pld_medio_se_co", "cmo_medio_se_co", "cmo_medio_n", "carga_media_sin")),
        ]
        self.assertEqual({n: visto[n] for n in nossas}, dict.fromkeys(nossas, "calculado"))
        # Só o percentual que o ONS publica por dia sai sem conta.
        self.assertEqual({n for n, e in visto.items() if e == "publicado"}, {
            *(("preco", f"armazenamento-12-meses-{s}") for s in ("se-co", "s", "ne", "n")),
            *(("hidrologia", f"afluencia-diaria-{s}") for s in ("se-co", "s", "ne", "n")),
        })

    def test_uma_falha_nao_derruba_as_outras(self):
        def quebra(_):
            raise RuntimeError("série com problema")

        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stderr(io.StringIO()) as saida, contextlib.redirect_stdout(io.StringIO()):
            destino, blocos = Path(pasta), {"indicadores": {}, "graficos": {}, "tabelas": {}}
            (destino / "ruim.json").write_text("anterior", encoding="utf-8")
            falhas = montar.montar(destino, commit="abcdef1", agora=datetime(2026, 12, 27, 1, 30, tzinfo=timezone.utc), paginas={"ruim": quebra, "boa": lambda c: {"gerado_em": c.gerado_em} | blocos})
            self.assertEqual(falhas, ["ruim"])
            self.assertEqual((destino / "ruim.json").read_text(encoding="utf-8"), "anterior")
            self.assertEqual(json.loads((destino / "boa.json").read_text(encoding="utf-8")), {"gerado_em": "2026-12-26T22:30:00-03:00"} | blocos)
            self.assertEqual(sorted(p.name for p in destino.iterdir()), ["boa.json", "falhas.tsv", "ruim.json"])
        self.assertIn("série com problema", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
