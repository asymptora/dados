"""Coletores da ANEEL para Distribuição: agregados por estado ponderados por
consumidores, limites, meses incompletos de fora e GD por estado e fonte."""

import gzip
import hashlib
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from coletor import distribuicao as d


def tabela(linhas):
    cols = ["IdeConjUndConsumidoras", "NumCNPJ", "SigIndicador", "AnoIndice", "NumPeriodoIndice", "VlrIndiceEnviado"]
    return {c: [l[i] for l in linhas] for i, c in enumerate(cols)}


def mes(conj, cnpj, ano, m, dec, fec, n):
    return [(conj, cnpj, "DEC", ano, m, dec), (conj, cnpj, "FEC", ano, m, fec), (conj, cnpj, "NumCon", ano, m, n)]


def em_sequencia(valores):
    total = 0.0
    for v in valores:
        total += v
    return total


class Distribuicao(unittest.TestCase):
    def setUp(self):
        linhas = []
        for m in range(1, 13):
            linhas += mes(1, 10, 2025, m, 1.0, 0.5, 100)  # SP, 12 h no ano, acima do limite 10
            linhas += mes(2, 10, 2025, m, 0.5, 0.2, 300)  # SP, 6 h no ano, abaixo do limite 10
            linhas += mes(3, 20, 2025, m, 2.0, 1.0, 50)  # BA
        linhas += mes(1, 10, 2026, 1, 1.0, 0.5, 100)  # mês incompleto: falta a BA
        self.ind = tabela(linhas)
        self.lim = {(1, 2025, "DEC"): 10.0, (1, 2025, "FEC"): 8.0, (2, 2025, "DEC"): 10.0, (2, 2025, "FEC"): 8.0}
        self.linhas = d.continuidade(self.ind, self.lim, {10: "SP", 20: "BA"}, {})

    def linha(self, periodo, uf):
        return next(l for l in self.linhas if l[0] == periodo and l[1] == uf)

    def test_mes_incompleto_fica_de_fora(self):
        self.assertFalse(any(l[0].startswith("2026") for l in self.linhas))

    def test_anual_ponderado_por_consumidores(self):
        sp = self.linha("2025", "SP")
        # (12 x 100 + 6 x 300) / 400 = 7,5 horas; limite 10; 100 consumidores acima.
        self.assertEqual(sp[4], 400)
        self.assertAlmostEqual(sp[5], 7.5)
        self.assertAlmostEqual(sp[7], 10.0)
        self.assertEqual(sp[9], 100)
        self.assertEqual(self.linha("2025", "BA")[7], "")

    def test_doze_meses(self):
        self.assertAlmostEqual(self.linha("2025-01/2025-12", "SP")[5], 7.5)

    def test_igual_ao_limite_nao_esta_acima(self):
        # Doze meses de 0,03 são 0,36; somados em ponto flutuante, 0.3600000000000001.
        self.assertGreater(em_sequencia([0.03] * 12), 0.36)
        linhas = [x for m in range(1, 13) for x in mes(1, 10, 2025, m, 0.03, 0.03, 100)]
        saida = d.continuidade(tabela(linhas), {(1, 2025, "DEC"): 0.36, (1, 2025, "FEC"): 0.35}, {10: "SP"}, {})
        ano = next(l for l in saida if l[0] == "2025")
        self.assertEqual((ano[9], ano[10]), (0, 100))

    def test_periodo_pesa_cada_mes_pelos_consumidores(self):
        # Prodist, Módulo 8, itens 202 e 204: soma de DEC x consumidores do mês, dividida
        # pela média mensal de consumidores. Onze meses de 1 h com 100 e um de 3 h com 400:
        # (11 x 100 + 3 x 400) / 125 = 18,4 horas. A soma simples daria 14.
        linhas = [x for m in range(1, 13) for x in mes(1, 10, 2025, m, 3.0 if m == 12 else 1.0, 0.5, 400 if m == 12 else 100)]
        saida = d.continuidade(tabela(linhas), {(1, 2025, "DEC"): 15.0, (1, 2025, "FEC"): 6.0}, {10: "SP"}, {})
        for periodo in ("2025", "2025-01/2025-12"):
            linha = next(l for l in saida if l[0] == periodo)
            self.assertEqual((linha[4], linha[5], linha[6]), (125, 18.4, 6.0))
        # O conjunto passa do limite de 15 h pela conta do Prodist, e não pela soma.
        self.assertEqual(next(l for l in saida if l[0] == "2025")[9:11], [125, 0])

    def test_falta_so_o_fec(self):
        # Uma distribuidora enviou DEC e consumidores de 06/2025, sem o FEC: o DEC entra, e o mês
        # fica marcado, porque o FEC do estado sai só dos outros conjuntos.
        linhas = [x for m in range(1, 13) for x in mes(1, 10, 2025, m, 1.0, 0.5, 100) + mes(2, 10, 2025, m, 3.0, 1.0, 300) if not (x[0] == 2 and x[2] == "FEC" and m == 6)]
        saida = d.continuidade(tabela(linhas), {(c, 2025, i): 20.0 for c in (1, 2) for i in ("DEC", "FEC")}, {10: "SP"}, {})
        junho = next(l for l in saida if l[0] == "2025-06")
        self.assertEqual((junho[4], junho[5], junho[6], junho[-1]), (400, 2.5, 0.5, "parcial"))
        ano = next(l for l in saida if l[0] == "2025")
        # FEC: onze meses de 0,875 e um de 0,5, com os mesmos 400 consumidores.
        self.assertEqual((ano[4], ano[5], ano[6], ano[-1]), (400, 30.0, 10.125, "parcial"))
        self.assertEqual(ano[9:11], [300, 0], "sem o ano inteiro de FEC, o conjunto não entra na conta do FEC")

    def test_queda_de_consumidores_marca_o_mes_e_os_periodos(self):
        # Em 03/2026, os 121 conjuntos de uma distribuidora vieram com um consumidor cada.
        linhas = []
        for m in range(1, 13):
            linhas += mes(1, 10, 2025, m, 1.0, 0.5, 1 if m == 3 else 100)
            linhas += mes(2, 20, 2025, m, 1.0, 0.5, 51 if m == 3 else 100)  # muda de porte
        saida = d.continuidade(tabela(linhas), self.lim, {10: "SC", 20: "BA"}, {})
        marcas = {(l[0], l[1]): l[-1] for l in saida}
        self.assertEqual({k for k, v in marcas.items() if v != "completo"}, {("2025-03", "SC"), ("2025", "SC"), ("2025-01/2025-12", "SC")})
        self.assertEqual(marcas["2025-03", "SC"], "suspeito")
        self.assertEqual(next(l for l in saida if l[:2] == ["2025-03", "SC"])[4], 1, "o valor da fonte não muda")
        self.assertEqual(next(l for l in saida if l[:2] == ["2025", "SC"])[4], 100, "o período usa o peso corrigido")

    def test_consumidores_errados_nao_mudam_o_indicador(self):
        def ano(errado, quando=6):
            linhas = [x for m in range(1, 13) for x in mes(1, 10, 2025, m, float(m), 0.5, 100) + mes(2, 10, 2025, m, 1.0, 0.5, 300)]
            tab = tabela(linhas)
            i = next(i for i, l in enumerate(linhas) if l[:3] == (1, 10, "NumCon") and l[4] == quando)
            tab["VlrIndiceEnviado"][i] = errado
            return {l[0]: l[4:7] for l in d.continuidade(tab, self.lim, {10: "SP"}, {})}
        certo = ano(100)
        # Um consumidor, um algarismo a menos ou a mais, e o erro no primeiro e no último mês.
        for errado, quando in ((1, 6), (10, 6), (1000, 6), (100000, 6), (1, 1), (100000, 1), (1, 12), (100000, 12)):
            with self.subTest(errado=errado, quando=quando):
                saida = ano(errado, quando)
                self.assertEqual(saida["2025"], certo["2025"])
                self.assertEqual(saida["2025-01/2025-12"], certo["2025-01/2025-12"])
                self.assertEqual(saida[f"2025-{quando:02d}"][1:], certo[f"2025-{quando:02d}"][1:])

    def test_mudanca_de_porte_nao_e_erro(self):
        def trocados(valores, conj=1):
            base = {(9, 2025, m): 100.0 for m in range(1, 13)}  # um conjunto que existe desde o início
            return set(d.meses_trocados(base | {(conj, 2025, m): float(n) for m, n in valores.items()}))
        # Passa a atender dez vezes mais, ou menos, e continua assim.
        self.assertEqual(trocados({m: 100 if m < 7 else 1000 for m in range(1, 13)}), set())
        self.assertEqual(trocados({m: 1000 if m < 7 else 100 for m in range(1, 13)}), set())
        # Conjunto novo que cresce, como o 17402, de Alagoas: acima de antes e abaixo de depois.
        self.assertEqual(trocados({3: 39, 4: 5258, 5: 37903, 6: 37903, 7: 37935}), set())
        self.assertEqual(trocados({5: 5}), set())
        # Nascer pequeno é normal; nascer com um número dez vezes maior que os seguintes, não.
        self.assertEqual(trocados({3: 5000, 4: 500, 5: 510, 6: 505}), {(1, 2025, 3)})
        self.assertEqual(trocados({3: 500, 4: 510, 5: 505, 6: 5}), set())
        self.assertEqual(trocados({3: 500, 4: 510, 5: 505, 6: 5000}), {(1, 2025, 6)})
        # No primeiro e no último mês da base, o número baixo é erro.
        self.assertEqual(trocados({m: 5 if m == 12 else 500 for m in range(1, 13)}), {(1, 2025, 12)})
        self.assertEqual(trocados({1: 39, 2: 5258, 3: 5256, 4: 5250}), {(1, 2025, 1)})

    def test_indicador_calculado_com_os_consumidores_errados(self):
        # O conjunto 14503, do Pará, em 11/2025: consumidores e DEC errados juntos.
        consumidores = {8: 4736, 9: 4742, 10: 4749, 11: 752, 12: 5077}
        dec = {8: 1.01, 9: 0.53, 10: 0.31, 11: 8.69, 12: 0.89}
        fec = {8: 0.74, 9: 0.20, 10: 0.42, 11: 2.14, 12: 0.39}
        def linhas(valor):
            tab = [x for m in range(1, 8) for x in mes(1, 10, 2025, m, 0.5, 0.5, 4700)]
            for m in consumidores:
                tab += mes(1, 10, 2025, m, valor or dec[m], fec[m] if valor is None else 0.4, consumidores[m])
            return {l[0]: l for l in d.continuidade(tabela(tab), {}, {10: "PA"}, {})}
        novembro = linhas(None)["2025-11"]
        self.assertEqual(novembro[4], 752, "o número publicado continua na linha do mês")
        self.assertEqual(novembro[5:7], [round(8.69 * 752 / 4745.5, 4), round(2.14 * 752 / 4745.5, 4)])
        # Com o DEC no padrão, só o peso estava errado: o publicado fica.
        self.assertEqual(linhas(0.7)["2025-11"][5], 0.7)

    def test_indicador_com_o_mesmo_erro(self):
        erro = d.indicador_com_o_mesmo_erro
        # A razão, e não a diferença: 0,00002 está a 0,6 de 0,6, e 1,54, a 0,94.
        self.assertFalse(erro({"DEC": 1.54, "FEC": 1.04}, 1 / 77000, {"DEC": [0.6, 0.5, 0.7], "FEC": [0.4]}))
        self.assertTrue(erro({"DEC": 8.69, "FEC": 2.14}, 0.153, {"DEC": [0.8, 0.9], "FEC": [0.3]}))
        # Um mês com DEC alto de verdade: o FEC no padrão desempata.
        self.assertFalse(erro({"DEC": 4.0, "FEC": 0.4}, 0.1, {"DEC": [1.0], "FEC": [0.4]}))
        # Sem com o que comparar, fica o publicado.
        for publicado, vizinhos in (({"DEC": 0.0}, {"DEC": [1.0]}), ({"DEC": 2.0}, {"DEC": []}), ({"DEC": 2.0}, {"DEC": [0.0]}), ({}, {})):
            self.assertFalse(erro(publicado, 0.1, vizinhos))

    def test_estado_do_conjunto_pelos_municipios(self):
        base = (
            '"DatGeracaoConjuntoDados";"IdeConjUnidConsumidoras";"CodMunicipio";"NomMunicipio";"SigUF"\r\n'
            '"2026-12-05";"1";"5003207";"Corumbá";"MS"\r\n'  # um estado só, diferente do da distribuidora
            '"2026-12-05";"2";"3106200";"A";"MG"\r\n"2026-12-05";"2";"3106201";"B";"MG"\r\n"2026-12-05";"2";"3550308";"C";"SP"\r\n'  # maioria em MG
            '"2026-12-05";"3";"3550308";"C";"SP"\r\n"2026-12-05";"3";"4106902";"D";"PR"\r\n'  # empate
            '"2026-12-05";"4";"1729999";;\r\n'  # sem nome nem sigla: vale o código do IBGE
        ).encode("latin-1")
        municipios = d.municipios_por_estado(base)
        self.assertEqual(municipios, {1: {"MS": 1}, 2: {"MG": 2, "SP": 1}, 3: {"SP": 1, "PR": 1}, 4: {"TO": 1}})
        self.assertEqual([d.estado_do_conjunto(municipios.get(c), "SP") for c in (1, 2, 3, 4, 5)], ["MS", "MG", "SP", "TO", "SP"])
        self.assertIsNone(d.estado_do_conjunto(None, None))
        linhas = [x for m in range(1, 13) for c in (1, 3) for x in mes(c, 10, 2025, m, float(c), 0.5, 100)]
        saida = d.continuidade(tabela(linhas), {}, {10: "SP"}, {}, municipios)
        self.assertEqual({l[1]: l[5] for l in saida if l[0] == "2025"}, {"MS": 12.0, "SP": 36.0})

    def test_municipio_com_codigo_desconhecido_e_erro(self):
        with self.assertRaises(d.ErroDeEsquema):
            d.municipios_por_estado(b'"IdeConjUnidConsumidoras";"CodMunicipio"\r\n"1";"9900001"\r\n')

    def test_gd_por_estado_e_fonte(self):
        gd = {"AnmPeriodoReferencia": ["12/2026"] * 3, "SigUF": ["SP", "SP", "BA"], "SigTipoGeracao": ["UFV", "UFV", "EOL"], "MdaPotenciaInstaladaKW": [5.0, 3.0, 10.0], "QtdUCRecebeCredito": [1, 2, 1]}
        self.assertEqual(d.geracao_distribuida(gd), [["2026-12", "BA", "Nordeste", "eolica", 1, 10.0, 1], ["2026-12", "SP", "Sudeste", "solar", 2, 8.0, 3]])

    def test_novo_mes_em(self):
        # Mês novo: a data da coleta; mesmo mês: a data em que ele apareceu.
        self.assertEqual(d.novo_mes_em({}, "2026-07", "2026-12-20T09:00:00-03:00"), "2026-12-20T09:00:00-03:00")
        anterior = {"continuidade_ate": "2026-07", "novo_mes_em": "2026-12-20T09:00:00-03:00"}
        self.assertEqual(d.novo_mes_em(anterior, "2026-07", "2026-12-28T09:00:00-03:00"), "2026-12-20T09:00:00-03:00")
        self.assertEqual(d.novo_mes_em(anterior, "2026-08", "2026-12-28T09:00:00-03:00"), "2026-12-28T09:00:00-03:00")

    def test_links_da_pagina(self):
        pagina = '<a href="https://dadosabertos.aneel.gov.br/dataset/x/resource/y/download/a.parquet">'
        self.assertEqual(d.links(pagina), {"a.parquet": "https://dadosabertos.aneel.gov.br/dataset/x/resource/y/download/a.parquet"})


def _parquet(colunas) -> bytes:
    destino = io.BytesIO()
    pq.write_table(pa.table(colunas), destino)
    return destino.getvalue()


class Originais(unittest.TestCase):
    """A coleta completa, com arquivos pequenos no formato dos da ANEEL."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name)
        self.agora = datetime(2026, 12, 28, 16, 30, tzinfo=timezone.utc)
        linhas = [l for m in range(1, 13) for l in mes(1, 10, 2025, m, 1.0, 0.5, 100)]
        continuidade, limite = d.ARQUIVOS[d.CONTINUIDADE]
        self.gd = d.ARQUIVOS[d.GD][0]
        self.arquivos = {
            continuidade: _parquet({**tabela(linhas), "SigAgente": ["X"] * len(linhas)}),
            limite: "IdeConjUndConsumidoras;AnoLimiteQualidade;SigIndicador;VlrLimite\n1;2025;DEC;10,0\n1;2025;FEC;8,0\n".encode("latin-1"),
            self.gd: self.empreendimentos(5.0),
            d.ARQUIVOS[d.MUNICIPIOS][0]: b'"IdeConjUnidConsumidoras";"CodMunicipio"\r\n"1";"3550308"\r\n',
        }

    def empreendimentos(self, kw):
        return _parquet(
            {
                "AnmPeriodoReferencia": ["12/2026"], "NumCNPJDistribuidora": [10], "SigUF": ["SP"], "SigTipoGeracao": ["UFV"],
                "MdaPotenciaInstaladaKW": [kw], "QtdUCRecebeCredito": [1],
                "NomTitularEmpreendimento": ["Fulana de Tal"], "NumCPFCNPJ": ["***.111.111-**"], "CodCEP": ["01000-000"],
                "CodEmpreendimento": ["GD.SP.1"], "NumCoordNSub": [-23.5],
            }
        )

    def obter(self, url):
        if url.startswith(d.PORTAL) and "/download/" not in url:
            return "".join(f'<a href="{d.PORTAL}x/resource/y/download/{n}">' for n in self.arquivos).encode()
        return self.arquivos[url.rsplit("/", 1)[-1]]

    def coletar(self):
        self.agora += timedelta(days=7)
        return d.coletar(self.raiz, self.agora - timedelta(days=7), obter=self.obter, esperar=lambda s: None)

    def estado(self):
        return json.loads((self.raiz / "estado/distribuicao.json").read_text(encoding="utf-8"))["arquivos"]

    def test_guarda_os_originais_uma_vez(self):
        self.assertEqual(len(self.coletar()["originais"]), 4)
        entradas = self.estado()
        for nome, entrada in entradas.items():
            self.assertEqual((entrada["release"], entrada["bytes"]), ("dados-2026-12", len(self.arquivos[nome])))
            self.assertTrue((self.raiz / ".bruto/dados-2026-12" / entrada["anexo"]).exists())
        limite = d.ARQUIVOS[d.CONTINUIDADE][1]
        self.assertEqual(gzip.decompress((self.raiz / ".bruto/dados-2026-12" / entradas[limite]["anexo"]).read_bytes()), self.arquivos[limite])
        self.assertEqual(self.coletar(), {"mudou": False, "originais": []})

    def test_so_o_que_mudou_e_guardado_de_novo(self):
        self.coletar()
        antes = self.estado()
        self.arquivos[self.gd] = self.empreendimentos(7.0)
        resumo = self.coletar()
        self.assertTrue(resumo["mudou"])
        self.assertEqual(resumo["originais"], [self.estado()[self.gd]["anexo"]])
        self.assertEqual({n: e for n, e in self.estado().items() if n != self.gd}, {n: e for n, e in antes.items() if n != self.gd})

    def test_original_de_gd_fica_inteiro_e_confere_com_o_sha256(self):
        self.coletar()
        entrada = self.estado()[self.gd]
        anexo = (self.raiz / ".bruto/dados-2026-12" / entrada["anexo"]).read_bytes()
        self.assertEqual(anexo, self.arquivos[self.gd], "byte a byte, com todas as colunas")
        self.assertEqual(hashlib.sha256(anexo).hexdigest(), entrada["sha256"])


if __name__ == "__main__":
    unittest.main()
