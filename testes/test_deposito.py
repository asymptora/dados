"""Depósito no Zenodo: metadados, versão, arquivo e a ordem dos pedidos, sem rede."""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from deposito import __main__ as d

COMMIT = "a" * 40


class Metadados(unittest.TestCase):
    def setUp(self):
        self.citacao = d.le_citacao(d.CITACAO.read_text(encoding="utf-8"))
        self.dados = d.metadados(self.citacao, COMMIT)

    def test_os_dois_autores_com_orcid(self):
        self.assertEqual([a["name"] for a in self.dados["creators"]], ["Cazuza, Higor", "Cazuza, Janaína"])
        for autor in self.dados["creators"]:
            self.assertRegex(autor["orcid"], r"^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$")

    def test_titulo_e_versao_sao_os_da_citacao(self):
        self.assertEqual(self.dados["title"], self.citacao["title"])
        self.assertEqual(self.dados["version"], self.citacao["version"])
        self.assertIn(COMMIT, self.dados["description"])

    def test_a_nota_entra_so_na_versao_dela(self):
        notas = {self.citacao["version"]: "Carga de 25/12: 65,06 < 85,80 GW.", "2030.01": "de outra versão"}
        descricao = d.metadados(self.citacao, COMMIT, notas)["description"]
        self.assertIn("<p>Carga de 25/12: 65,06 &lt; 85,80 GW.</p>", descricao)
        self.assertNotIn("de outra versão", descricao)
        self.assertEqual(descricao.count("<p>"), self.dados["description"].count("<p>") + 1)

    def test_a_versao_de_janeiro_conta_o_erro_de_25_12(self):
        notas = d.le_notas(d.NOTAS.read_text(encoding="utf-8"))
        descricao = d.metadados(self.citacao | {"version": "2027.01"}, COMMIT, notas)["description"]
        for trecho in ("25/12", "65,06 GW", "85,80 GW", "versão 2026.12"):
            self.assertIn(trecho, descricao)
        # O depósito 2026.12 já está publicado e não muda.
        self.assertNotIn("2026.12", notas)

    def test_nota_de_versao_fora_do_formato_e_recusada(self):
        for texto in ('{"2027.1": "a"}', '{"2027.01": ""}', '{"2027.01": ["a"]}'):
            with self.assertRaises(d.Recusa):
                d.le_notas(texto)

    def test_versao_fora_do_formato_e_recusada(self):
        texto = d.CITACAO.read_text(encoding="utf-8").replace(f'version: "{self.citacao["version"]}"', 'version: "1.0"')
        with self.assertRaises(d.Recusa):
            d.le_citacao(texto)

    def test_versao_repetida_e_recusada(self):
        registro = {"versoes": [{"versao": "2026.12", "deposito": 7}]}
        self.assertEqual(d.anterior(registro, "2027.01"), 7)
        self.assertIsNone(d.anterior({"versoes": []}, "2026.12"))
        with self.assertRaises(d.Recusa):
            d.anterior(registro, "2026.12")


class Arquivo(unittest.TestCase):
    def test_leva_o_commit_e_a_citacao_uma_vez(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta) / "repo"
            raiz.mkdir()

            def git(*partes: str) -> str:
                base = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
                return subprocess.run([*base, *partes], cwd=raiz, check=True, capture_output=True, text=True).stdout.strip()

            git("init", "-q")
            (raiz / "serie.csv").write_text("a\n1\n")
            git("add", "."), git("commit", "-qm", "um")
            sem = git("rev-parse", "HEAD")
            (raiz / "serie.csv").write_text("a\n2\n")
            (raiz / "CITATION.cff").write_text("versao\n")
            git("add", "."), git("commit", "-qm", "dois")
            com = git("rev-parse", "HEAD")
            for commit, valor in ((sem, "a\n1\n"), (com, "a\n2\n")):
                with zipfile.ZipFile(d.monta_arquivo(commit, "2026.12", Path(pasta) / commit, raiz)) as z:
                    arquivos = sorted(n for n in z.namelist() if not n.endswith("/"))
                    self.assertEqual(arquivos, ["asymptora-dados-2026.12/CITATION.cff", "asymptora-dados-2026.12/serie.csv"])
                    self.assertEqual(z.read("asymptora-dados-2026.12/serie.csv").decode(), valor)


class Envio(unittest.TestCase):
    def _envia(self, ultimo: int | None, publicado: bool = False, soma: str | None = None):
        pedidos: list[tuple[str, str]] = []

        def pede(metodo, endereco, chave, corpo=None, tipo="", tamanho=None):
            pedidos.append((metodo, endereco.removeprefix(d.ZENODO)))
            if endereco.endswith("/newversion"):
                return {"id": ultimo, "links": {"latest_draft": f"{d.ZENODO}/api/deposit/depositions/9"}}
            if "/bucket/" in endereco:
                return {"checksum": "md5:" + (soma or hashlib.md5(corpo.read()).hexdigest())}
            arquivos = [{"id": "velho"}] if ultimo else []
            return {"id": 9, "submitted": publicado, "files": arquivos, "links": {"bucket": f"{d.ZENODO}/bucket/b"}}

        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "a.zip"
            arquivo.write_bytes(b"dados")
            d.envia(arquivo, {}, ultimo, "chave", pede)
        return pedidos

    def test_primeira_versao(self):
        base = "/api/deposit/depositions"
        self.assertEqual(self._envia(None), [("POST", base), ("PUT", "/bucket/b/a.zip"), ("PUT", f"{base}/9"), ("GET", f"{base}/9")])

    def test_versao_seguinte_troca_os_arquivos(self):
        pedidos = self._envia(7)
        self.assertEqual(pedidos[0], ("POST", "/api/deposit/depositions/7/actions/newversion"))
        self.assertIn(("DELETE", "/api/deposit/depositions/9/files/velho"), pedidos)

    def test_nunca_publica(self):
        for ultimo in (None, 7):
            self.assertFalse([p for p in self._envia(ultimo) if "publish" in p[1]])

    def test_deposito_publicado_ou_arquivo_diferente_param(self):
        with self.assertRaises(d.Recusa):
            self._envia(None, publicado=True)
        with self.assertRaises(d.Recusa):
            self._envia(None, soma="0" * 32)

    def test_a_chave_so_vai_para_o_zenodo(self):
        with self.assertRaises(d.Recusa):
            d._pede("GET", "https://zenodo.org.exemplo.com/api", "chave")


class Registro(unittest.TestCase):
    def test_formato(self):
        registro = json.loads(d.VERSOES.read_text(encoding="utf-8"))
        self.assertEqual(set(registro), {"conjunto", "versoes"})
        for v in registro["versoes"]:
            self.assertEqual(set(v), {"versao", "deposito", "doi", "commit", "publicado_em"})
            self.assertRegex(v["commit"], r"^[0-9a-f]{40}$")


if __name__ == "__main__":
    unittest.main()
