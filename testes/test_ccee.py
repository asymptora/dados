"""Coletor do PLD da CCEE: lê os links da página pública, espera 10 s entre
pedidos, converte o CSV da fonte e só regrava o que mudou."""

import gzip
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from coletor import ccee, estado
from coletor.esquema import ErroDeEsquema

PAGINA = """
<li class="resource-item" data-id="a"><a class="heading" href="/dataset/pld_horario/resource/a" title="pld_horario_2026 ">x</a>
<a class="btn" href="https://pda-download.ccee.org.br/AAA/content">Baixar</a></li>
<li class="resource-item" data-id="b"><a class="heading" href="/dataset/pld_horario/resource/b" title="pld_historico_semanal_2001_2020 ">x</a>
<a class="btn" href="https://pda-download.ccee.org.br/BBB/content">Baixar</a></li>
"""
CABECALHO = '"MES_REFERENCIA";"SUBMERCADO";"PERIODO_COMERCIALIZACAO";"DIA";"HORA";"PLD_HORA"\r\n'


def arquivo(valor=lambda sub, hora: "61.5" if sub == "NORTE" else "57.31", horas=range(24), subs=("SUDESTE", "SUL", "NORDESTE", "NORTE"), mes="202612", dia="20"):
    """O CSV da CCEE com um só dia, 20/12/2026, da última hora para a primeira."""
    corpo = "".join(f'"{mes}";{s};1;"{dia}";"{h:02d}";{valor(s, h)}\r\n' for h in reversed(horas) for s in subs)
    return (CABECALHO + corpo).encode("iso-8859-2")


class Ccee(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)
        self.pedidos, self.esperas = [], []
        self.pagina, self.csv = PAGINA, arquivo()

    def tearDown(self):
        self._tmp.cleanup()

    def obter(self, url):
        self.pedidos.append(url)
        return self.pagina.encode() if url == ccee.PAGINA else self.csv

    def coletar(self):
        return ccee.coletar(self.raiz, datetime(2026, 12, 20, 16, 7, tzinfo=timezone.utc), obter=self.obter, esperar=self.esperas.append)

    def test_links_da_pagina(self):
        self.assertEqual(ccee.arquivos(PAGINA), {2026: "https://pda-download.ccee.org.br/AAA/content"})

    def test_coleta_e_formato(self):
        resumo = self.coletar()
        self.assertTrue(resumo["mudou"])
        self.assertEqual(resumo["cobre_ate"], "2026-12-20")
        self.assertEqual(self.esperas, [10.0])
        texto = (self.raiz / "series/ccee/pld-horario/2026/2026-12.csv").read_text(encoding="utf-8")
        self.assertIn("CC BY 4.0", texto)
        dados = [l for l in texto.splitlines() if not l.startswith("#")]
        self.assertEqual(len(dados), 1 + 96)
        self.assertEqual(
            dados[:6],
            ["instante,submercado,pld_rs_mwh,qualidade", "2026-12-20T00:00-03:00,N,61.50,completo", "2026-12-20T00:00-03:00,NE,57.31,completo",
             "2026-12-20T00:00-03:00,S,57.31,completo", "2026-12-20T00:00-03:00,SE,57.31,completo", "2026-12-20T01:00-03:00,N,61.50,completo"],
        )

    def test_sem_mudanca_sem_regravar(self):
        self.coletar()
        self.assertFalse(self.coletar()["mudou"])

    def recusa(self, motivo):
        with self.assertRaisesRegex(ErroDeEsquema, motivo):
            self.coletar()

    def test_pagina_sem_arquivos_e_falha(self):
        self.pagina = "<html>em manutenção</html>"
        self.recusa("nenhum arquivo pld_horario de 2026")

    def test_dia_sem_as_24_horas_ou_sem_um_submercado_e_recusado(self):
        self.csv = arquivo(horas=range(23))
        self.recusa("2026-12-20 com 92 de 96 valores")
        self.csv = arquivo(subs=("SUDESTE", "SUL", "NORDESTE"))
        self.recusa("2026-12-20 com 72 de 96 valores")

    def test_hora_repetida_e_recusada(self):
        self.csv = arquivo(horas=[*range(24), 5])
        self.recusa("4 repetidos")

    def test_valor_fora_do_piso_e_do_teto_e_recusado(self):
        self.csv = arquivo(lambda s, h: "57.30" if h == 3 else "57.31")
        self.recusa("57.30 em 2026-12-20T03:00-03:00")
        self.csv = arquivo(lambda s, h: "1611.05" if h == 19 else "1611.04")
        self.recusa("fora do piso .57.31. e do teto horário .1611.04.")
        self.csv = arquivo(lambda s, h: "nan")
        self.recusa("nan em")

    def test_arquivo_ilegivel_e_recusado(self):
        self.csv = b"<html>erro</html>"
        self.recusa("arquivo sem linhas")
        self.csv = arquivo(lambda s, h: "abc")
        self.recusa("linha 2: ValueError")

    def test_arquivo_recusado_nao_troca_o_que_estava(self):
        self.coletar()
        antes = {p: p.read_bytes() for p in self.raiz.rglob("*") if p.is_file()}
        self.csv = arquivo(horas=range(23))
        self.recusa("92 de 96")
        self.assertEqual(antes, {p: p.read_bytes() for p in self.raiz.rglob("*") if p.is_file()})

    def test_limites_de_cada_ano(self):
        faixas = ccee.limites()
        self.assertEqual(sorted(faixas), list(range(ccee.PRIMEIRO_ANO, max(faixas) + 1)))
        self.assertEqual(faixas[2026], (57.31, 1611.04))
        self.assertEqual(faixas[2027], (46.32, 1688.63))
        self.assertTrue(all(piso < teto for piso, teto in faixas.values()))

    def test_original_vai_para_a_release_do_mes(self):
        resumo = self.coletar()
        entrada = ccee.carregar(self.raiz)["arquivos"]["pld_horario_2026"]
        self.assertEqual(entrada["release"], "dados-2026-12")
        self.assertEqual(entrada["anexo"], f"pld_horario_2026.{entrada['sha256'][:12]}.csv.gz")
        self.assertEqual(resumo["originais"], [entrada["anexo"]])
        guardado = self.raiz / ".bruto" / "dados-2026-12" / entrada["anexo"]
        self.assertEqual(gzip.decompress(guardado.read_bytes()), self.csv)
        self.assertEqual(hashlib.sha256(self.csv).hexdigest(), entrada["sha256"])
        guardado.unlink()
        self.assertEqual(self.coletar()["originais"], [], "o mesmo arquivo não é guardado duas vezes")

    def test_original_que_faltava_e_guardado_sem_mudar_a_serie(self):
        # Estado de antes desta versão: a série existe, sem o original.
        self.coletar()
        caminho = self.raiz / "estado" / "ccee.json"
        estado = json.loads(caminho.read_text(encoding="utf-8"))
        for campo in ("release", "anexo", "bytes"):
            estado["arquivos"]["pld_horario_2026"].pop(campo)
        caminho.write_text(json.dumps(estado), encoding="utf-8")
        serie = (self.raiz / "series/ccee/pld-horario/2026/2026-12.csv").read_bytes()
        resumo = self.coletar()
        self.assertFalse(resumo["mudou"], "guardar o original não é dado novo")
        self.assertEqual(len(resumo["originais"]), 1)
        self.assertEqual((self.raiz / "series/ccee/pld-horario/2026/2026-12.csv").read_bytes(), serie)
        self.assertEqual(self.coletar()["originais"], [])

    def test_na_vespera_da_virada_baixa_tambem_o_ano_seguinte(self):
        self.pagina = PAGINA + PAGINA.replace("2026", "2027").replace("AAA", "CCC")
        noite = datetime(2026, 12, 31, 21, 39, tzinfo=estado.BRASILIA)
        em_2027 = arquivo(mes="202701", dia="01")

        def obter(url):
            return em_2027 if "CCC" in url else self.obter(url)

        resumo = ccee.coletar(self.raiz, noite, obter=obter, esperar=self.esperas.append)
        self.assertEqual((resumo["anos"], resumo["cobre_ate"]), ([2026, 2027], "2027-01-01"))

    def com_o_ano_seguinte(self, em_2027, agora=datetime(2026, 12, 30, 21, 39, tzinfo=estado.BRASILIA)):
        pagina = PAGINA + PAGINA.replace("2026", "2027").replace("AAA", "CCC")
        respostas = {ccee.PAGINA: pagina.encode(), "https://pda-download.ccee.org.br/CCC/content": em_2027}
        return ccee.coletar(self.raiz, agora, obter=lambda url: respostas.get(url, self.csv), esperar=self.esperas.append)

    def test_ano_seguinte_so_com_o_cabecalho_nao_impede_o_ano_corrente(self):
        # O arquivo de 2027 como a CCEE o criou em 30/12/2026: 68 bytes, sem aspas.
        vazio = b"MES_REFERENCIA;SUBMERCADO;PERIODO_COMERCIALIZACAO;DIA;HORA;PLD_HORA\n"
        self.assertEqual(len(vazio), 68)
        for so_titulos in (vazio, CABECALHO.encode()):
            resumo = self.com_o_ano_seguinte(so_titulos)
            self.assertEqual((resumo["sem_dado"], resumo["cobre_ate"]), ([2027], "2026-12-20"))
        self.assertEqual(list(ccee.carregar(self.raiz)["arquivos"]), ["pld_horario_2026"])
        self.assertFalse((self.raiz / ccee.PASTA / "2027").exists())
        # Em 1º de janeiro, ainda vazio, também não é falha; com o primeiro dia, entra.
        em_janeiro = datetime(2027, 1, 1, 13, 7, tzinfo=estado.BRASILIA)
        self.assertEqual(self.com_o_ano_seguinte(vazio, em_janeiro)["sem_dado"], [2027])
        resumo = self.com_o_ano_seguinte(arquivo(mes="202701", dia="01"), em_janeiro)
        self.assertEqual((resumo["anos"], resumo["sem_dado"], resumo["cobre_ate"]), ([2027], [], "2027-01-01"))
        # Depois do primeiro dado, o arquivo que perde as linhas é recusado.
        with self.assertRaisesRegex(ErroDeEsquema, "PLD de 2027: arquivo sem linhas"):
            self.com_o_ano_seguinte(vazio, em_janeiro)

    def test_ano_seguinte_com_outro_cabecalho_ou_vazio_e_recusado(self):
        for conteudo in (b"", b"<html>erro</html>", b"MES_REFERENCIA;SUBMERCADO;DIA;HORA;PLD_HORA\n"):
            with self.assertRaisesRegex(ErroDeEsquema, "PLD de 2027: arquivo sem linhas"):
                self.com_o_ano_seguinte(conteudo)

    def test_ano_corrente_que_perde_as_linhas_e_recusado(self):
        self.coletar()
        self.csv = CABECALHO.encode()
        self.recusa("PLD de 2026: arquivo sem linhas")

    def test_nunca_usa_a_api(self):
        self.coletar()
        self.assertFalse(any("/api/" in u for u in self.pedidos))


if __name__ == "__main__":
    unittest.main()
