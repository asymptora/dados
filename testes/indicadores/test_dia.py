"""Dia fechado: quando fecha, quando sai versão nova, o que mudou e o formato dos arquivos."""

import copy
import io
import json
import shutil
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pandas as pd

from coletor import revisoes as revisoes_do_coletor
from coletor import series as series_do_coletor
from indicadores import __main__ as comando
from indicadores import dia, leitura, montar, pagina, preco
from testes.test_esquemas import ESQUEMAS, desencontros, erros

DIAS = sorted((leitura.RAIZ / "dias").glob("*.json"))


def as_(texto: str) -> datetime:
    return datetime.fromisoformat(f"{texto}:00-03:00")


class Gravados(unittest.TestCase):
    """Os arquivos de dias/, como estão no repositório."""

    def test_no_formato(self):
        self.assertGreaterEqual(len(DIAS), 5)
        for arquivo in DIAS:
            o = json.loads(arquivo.read_text(encoding="utf-8"))
            with self.subTest(arquivo.name):
                self.assertEqual(erros(ESQUEMAS["dia"], o), [])
                self.assertEqual(desencontros(o), [])
                self.assertEqual(o["dia"], arquivo.stem)
                f = o["fechamento"]
                versoes = [a["versao"] for a in f["anteriores"]] + [f["versao"]]
                self.assertEqual(versoes, sorted(set(versoes)))
                self.assertEqual(versoes[0], 1)


class Contas(unittest.TestCase):
    """Com as séries do repositório e um dia que a fonte já consolidou."""

    @classmethod
    def setUpClass(cls):
        cls.s = dia.carregar()

    def test_corte_vazio_nao_vira_zero(self):
        # Em 13/08/2024 o ONS deixou parte do valor final da solar vazia.
        s = dia.carregar(desde=date(2024, 8, 13))
        cortes = dia.cortes_por_dia(s, date(2024, 8, 13), 1).iloc[0]
        self.assertTrue(pd.isna(cortes["solar"]))
        self.assertGreater(cortes["eolica"], 0)
        solar = next(x for x in dia._graficos(s, date(2024, 8, 13))["corte-por-fonte"]["series"] if x["id"] == "solar")
        self.assertIn(None, solar["valores"])
        self.assertIn(0.0, solar["valores"], "a hora sem linha não teve corte")

    def test_soma_das_horas_e_o_corte_do_dia(self):
        d = date(2026, 12, 10)
        horas = dia._graficos(self.s, d)["corte-por-fonte"]["series"]
        self.assertAlmostEqual(sum(sum(x["valores"]) for x in horas), dia._indicadores(self.s, d)["corte_eolico_solar"]["valor"], places=4)

    def test_o_dia_nao_entra_na_faixa_do_corte(self):
        """O maior corte da série precisa aparecer acima do máximo, e não como o próprio máximo."""
        d = date(2026, 12, 20)
        dias = pd.date_range(end=pd.Timestamp(d), periods=dia.JANELA + 1, freq="D")
        cortes = pd.DataFrame({"eolica": [1000.0 * (i + 1) for i in range(len(dias))], "solar": 0.0}, index=dias)
        with mock.patch.object(dia, "cortes_por_dia", lambda s, ate, n=dia.JANELA: cortes.tail(n)):
            b = dia._indicadores(self.s, d)["corte_eolico_solar"]
        r = b["referencia"]
        self.assertEqual((b["valor"], r["minimo"], r["maximo"], r["amostra"]), (31, 1, 30, 30))
        self.assertEqual((r["descricao"], r["posicao"]), ("30 dias anteriores", {"situacao": "acima", "percentil": 100}))

    def test_dias_iguais_da_semana(self):
        r = dia._indicadores(self.s, date(2026, 12, 23))["carga_media"]["referencia"]
        self.assertEqual((r["descricao"], r["amostra"]), ("13 quartas-feiras anteriores", 13))
        quartas = [self.s.operacao.carga.loc[f"2026-{d}"].mean() / 1000 for d in ("09-23", "09-30", "10-07", "10-14", "10-21", "10-28", "11-04", "11-11", "11-18", "11-25", "12-02", "12-09", "12-16")]
        self.assertAlmostEqual(r["maximo"], max(quartas), places=5)
        self.assertAlmostEqual(r["minimo"], min(quartas), places=5)

    def test_revisao_so_com_a_primeira_publicacao_vista(self):
        h = pd.DataFrame(
            [
                ("2026-12-21", "eolica", "2026-12-22T13:10:00-03:00", None),
                ("2026-12-21", "eolica", "2026-12-23T13:10:00-03:00", 5.0),
                ("2026-12-21", "solar", "2026-12-22T13:10:00-03:00", 5.0),
                ("2026-12-22", "eolica", "2026-12-23T13:10:00-03:00", 6000.0),
                ("2026-12-22", "solar", "2026-12-23T13:10:00-03:00", 2000.0),
                ("2026-12-22", "solar", "2026-12-24T13:10:00-03:00", 4000.0),
                ("2026-12-15", "eolica", "2026-12-16T13:10:00-03:00", 1.0),
                ("2026-12-15", "solar", "2026-12-16T13:10:00-03:00", 1.0),
            ],
            columns=["data", "fonte", "coletado_em", "valor_final_mwh"],
        )
        s = mock.Mock(historico=h)
        self.assertEqual(dia._revisao(s, date(2026, 12, 22))["dias"], [{"data": "2026-12-22", "primeira_coleta": 8.0, "valor_atual": 10.0, "variacao": 25.0, "coletado_em": "2026-12-24T13:10:00-03:00"}])


class Correcao(unittest.TestCase):
    """A regra dos 2% com os dias e as séries do repositório."""

    def test_so_o_natal_de_2026_passa_do_limite(self):
        cargas = dia.carga_por_dia(leitura.RAIZ)
        fechados = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in DIAS if p.stem <= "2026-12-29"}
        # A versão 1 de 25/12 tem a carga que o ONS corrigiu depois.
        fechados["2026-12-25"]["indicadores"]["carga_media"]["valor"] = 65.0635
        self.assertEqual([d for d, o in fechados.items() if dia.carga_corrigida(o, cargas.get(d))], ["2026-12-25"])

    def test_media_das_24_horas(self):
        self.assertAlmostEqual(dia.carga_por_dia(leitura.RAIZ)["2026-12-10"], dia._indicadores(dia.carregar(), date(2026, 12, 10))["carga_media"]["valor"], places=6)


class Lacunas(unittest.TestCase):
    dia = date(2026, 12, 10)

    def falta(self, marcas=(), **cobre):
        colunas = ["data", "conjunto", "grandeza", "situacao", "motivo", "valor", "referencia", "resolvido_em"]
        q = pd.DataFrame(marcas, columns=colunas)
        s = mock.Mock(qualidade=q.assign(data=pd.to_datetime(q["data"])))
        conjuntos = {c: {"fonte": "CCEE" if c == "pld_horario" else "ONS", "cobre_ate": cobre.get(c.replace("-", "_"), "2026-12-10")} for c in dia.CONJUNTOS}
        return dia.lacunas(s, conjuntos, self.dia)

    def test_dia_completo(self):
        self.assertEqual(self.falta(), [])

    def test_conjunto_que_nao_chegou(self):
        self.assertEqual(self.falta(curva_carga="2026-12-09", pld_horario=None), ["O ONS não publicou a carga.", "A CCEE não publicou o PLD."])

    def test_marca_aberta_conta_e_corrigida_ou_suspeita_nao(self):
        nuclear = ("2026-12-10", "geracao-usina-2", "geracao nuclear", "ausente", "sem dados", None, 1.0, None)
        self.assertEqual(self.falta([nuclear]), ["O ONS não publicou a geração nuclear."])
        self.assertEqual(self.falta([(*nuclear[:-1], "2026-12-12T13:00:00-03:00")]), [])
        self.assertEqual(self.falta([(*nuclear[:3], "suspeito", "valor negativo", -1.0, 0.0, None)]), [])
        self.assertEqual(self.falta([("2026-12-09", *nuclear[1:])]), [])

    def test_carga_que_nao_fecha_com_a_geracao_segura_o_dia(self):
        marca = ("2026-12-10", "curva-carga", "carga e geracao", "parcial", "não fecham", 49186.5, 5000.0, None)
        self.assertEqual(self.falta([marca]), ["O ONS publicou o dia com diferença de até 49.186 MWmed numa hora entre a carga e a geração."])


class Versoes(unittest.TestCase):
    """O calendário, com as contas trocadas por um valor que o teste controla."""

    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.raiz = Path(self.pasta.name)
        (self.raiz / "estado").mkdir()
        (self.raiz / "revisoes").mkdir()
        self.valor, self.faltas, self.cobre, self.situacao = 10.0, {}, "2026-12-19", "em_dia"
        self.carga = 86.0
        modelo = json.loads(DIAS[0].read_text(encoding="utf-8"))

        def montado(ctx, s, d):
            o = copy.deepcopy(modelo)
            del o["fechamento"]
            o["dia"], o["gerado_em"] = str(d), ctx.gerado_em
            o["indicadores"]["corte_eolico_solar"]["valor"] = self.valor
            o["indicadores"]["carga_media"]["valor"] = self.carga
            return o

        for alvo, troca in (("montar", montado), ("carregar", lambda *_: SimpleNamespace(limites=preco.limites_do_pld())), ("lacunas", lambda s, c, d: self.faltas.get(str(d), [])), ("carga_por_dia", lambda raiz: {"2026-12-19": self.carga})):
            p = mock.patch.object(dia, alvo, troca)
            p.start()
            self.addCleanup(p.stop)

    def fechar(self, quando: str, **k) -> list[str]:
        conjuntos = [{"fonte": "ONS", "conjunto": c, "situacao": self.situacao, "motivo": None, "esperado_ate": None, "cobre_ate": self.cobre, "ultimo_completo": self.cobre} for c in dia.CONJUNTOS]
        (self.raiz / "estado" / "fontes.json").write_text(json.dumps({"conjuntos": conjuntos}), encoding="utf-8")
        (self.raiz / "estado" / "verificacao.json").write_text(json.dumps({"verificada_em": f"{quando}:00-03:00", "proxima_tentativa_em": f"{quando}:00-03:00"}), encoding="utf-8")
        return [p.stem for p in dia.fechar(self.raiz, "abcdef1", as_(quando), **k)]

    def ler(self, d="2026-12-19") -> dict:
        return json.loads((self.raiz / "dias" / f"{d}.json").read_text(encoding="utf-8"))["fechamento"]

    def revisar(self, detectada_em: str, relevante="sim", serie="cortes-horario", dias=("2026-12-19", "2026-12-19")):
        linha = {c: "" for c in revisoes_do_coletor.COLUNAS} | {"detectada_em": f"{detectada_em}:00-03:00", "serie": serie, "primeiro_dia": dias[0], "ultimo_dia": dias[1], "relevante": relevante}
        revisoes_do_coletor._gravar(self.raiz / "revisoes" / f"{detectada_em[:4]}.csv", revisoes_do_coletor.CABECALHO, revisoes_do_coletor.COLUNAS, [linha])

    def test_fecha_uma_vez_e_so_o_dia_que_chegou(self):
        self.assertEqual(self.fechar("2026-12-21T13:07"), ["2026-12-19"], "o dia 20 não tem nenhum dado")
        f = self.ler()
        self.assertEqual((f["versao"], f["fechado_em"], f["origem"], f["lacunas"], f["anteriores"]), (1, "2026-12-21T13:07:00-03:00", "no_fechamento", [], []))
        self.assertEqual(self.fechar("2026-12-21T14:07"), [])

    def test_montado_depois(self):
        self.fechar("2026-12-27T13:07", montado_depois=True)
        self.assertEqual(self.ler()["origem"], "montado_depois")
        self.fechar("2027-01-03T13:07")
        self.assertEqual((self.ler()["versao"], self.ler()["origem"]), (2, "montado_depois"), "a origem é a da primeira versão")

    def test_versoes_de_7_e_30_dias(self):
        self.fechar("2026-12-21T13:07")
        self.valor = 12.5
        self.assertEqual(self.fechar("2026-12-27T21:37"), [], "antes do prazo, a página não muda")
        self.assertEqual(self.fechar("2026-12-28T13:06"), ["2026-12-19"], "conta dias, e não horas")
        self.assertEqual(self.fechar("2026-12-28T21:37"), [])
        f = self.ler()
        self.assertEqual((f["versao"], f["anteriores"]), (2, [{"versao": 1, "fechado_em": "2026-12-21T13:07:00-03:00", "mudou": ["Corte eólico e solar: de 10,00 para 12,50 GWh."]}]))
        self.assertEqual(self.fechar("2027-01-19T21:37"), [])
        self.assertEqual(self.fechar("2027-01-20T13:07"), ["2026-12-19"])
        self.assertEqual([(a["versao"], a["mudou"]) for a in self.ler()["anteriores"]], [(1, ["Corte eólico e solar: de 10,00 para 12,50 GWh."]), (2, [])])
        self.assertEqual(self.fechar("2028-01-02T13:07"), [], "depois da terceira, o dia não muda pelo calendário")

    def test_depois_de_30_dias_parado_vai_direto_a_terceira(self):
        self.fechar("2026-12-21T13:07")
        self.assertEqual(self.fechar("2027-02-01T13:07"), ["2026-12-19"])
        self.assertEqual(self.ler()["versao"], 3)
        self.assertEqual(self.fechar("2027-02-01T14:07"), [])

    def test_reabrir_antecipa_a_versao(self):
        self.fechar("2026-12-28T13:10")
        self.valor = 12.5
        self.assertEqual(self.fechar("2027-01-01T11:00"), [], "sem o pedido, espera o calendário")
        self.assertEqual(self.fechar("2027-01-01T11:00", reabrir=[date(2026, 12, 19)]), ["2026-12-19"])
        f = self.ler()
        self.assertEqual(
            (f["versao"], f["fechado_em"], f["origem"], f["anteriores"]),
            (2, "2027-01-01T11:00:00-03:00", "no_fechamento", [{"versao": 1, "fechado_em": "2026-12-28T13:10:00-03:00", "mudou": ["Corte eólico e solar: de 10,00 para 12,50 GWh."]}]),
        )
        self.assertEqual(self.fechar("2027-01-01T11:05"), [], "sem a opção, a segunda execução não grava nada")
        self.assertEqual(self.fechar("2027-01-04T13:07"), [], "a versão 2 já saiu")
        self.assertEqual(self.fechar("2027-01-26T21:37"), [])
        self.assertEqual(self.fechar("2027-01-27T13:07"), ["2026-12-19"], "a versão 3 conta do fechamento, e não da reabertura")
        self.assertEqual(self.ler()["versao"], 3)

    def test_carga_corrigida_pela_fonte_abre_versao(self):
        # Como em 25/12/2026: fechou com 65,06 GW, e a fonte corrigiu para 85,80 no dia seguinte.
        self.carga = 65.06
        self.fechar("2026-12-28T13:10")
        self.carga = 65.06 * 1.02
        self.assertEqual(self.fechar("2026-12-29T13:07"), [], "até 2%, espera o calendário")
        self.carga = 85.80
        self.assertEqual(self.fechar("2026-12-29T13:07"), ["2026-12-19"])
        f = self.ler()
        self.assertEqual((f["versao"], f["correcao"], f["anteriores"][0]["mudou"]), (2, True, ["Carga média: de 65,06 para 85,80 GW."]))
        self.assertEqual(self.fechar("2026-12-29T13:08"), [], "a segunda execução não grava nada")

    def test_correcao_nao_tira_as_datas_do_calendario(self):
        self.fechar("2026-12-28T13:10")
        self.carga = 80.0
        self.fechar("2026-12-29T13:07")
        self.assertEqual(self.fechar("2027-01-03T21:37"), [])
        self.assertEqual(self.fechar("2027-01-04T13:07"), ["2026-12-19"], "a conferência de sete dias, com o número seguinte")
        self.assertEqual(self.ler()["versao"], 3)
        self.assertNotIn("correcao", self.ler())
        self.assertEqual(self.fechar("2027-01-05T13:07"), [])
        self.carga = 90.0
        self.assertEqual(self.fechar("2027-01-10T13:07"), ["2026-12-19"])
        self.assertEqual(self.fechar("2027-01-27T13:07"), ["2026-12-19"], "a de 30 dias")
        f = self.ler()
        self.assertEqual([(a["versao"], a.get("correcao", False)) for a in f["anteriores"]], [(1, False), (2, True), (3, False), (4, True)])
        self.assertEqual(f["versao"], 5)
        self.assertEqual(self.fechar("2027-02-20T13:07"), [])
        self.revisar("2027-03-01T13:07")
        self.valor = 11.0
        self.assertEqual(self.fechar("2027-03-01T13:08"), ["2026-12-19"], "a revisão relevante continua a valer depois da de 30 dias")
        self.carga = 86.0
        self.assertEqual(self.fechar("2028-01-02T13:07"), ["2026-12-19"], "a carga vale qualquer que seja a versão")

    def test_carga_nova_incompleta_nao_e_correcao(self):
        self.fechar("2026-12-28T13:10")
        self.carga, self.faltas = 30.0, {"2026-12-19": ["O ONS publicou o dia com a carga em 20 das 24 horas."]}
        self.assertEqual(self.fechar("2026-12-29T13:07"), [])
        self.faltas = {}
        self.assertEqual(self.fechar("2026-12-29T21:37"), ["2026-12-19"])

    def test_reabrir_sem_mudanca_nao_grava(self):
        self.fechar("2026-12-28T13:10")
        self.assertEqual(self.fechar("2027-01-01T11:00", reabrir=[date(2026, 12, 19)]), [])
        self.assertEqual(self.ler()["versao"], 1)
        self.assertEqual(self.fechar("2027-01-04T13:07"), ["2026-12-19"], "a conferência de sete dias continua de pé")

    def test_reabrir_para_com_erro_antes_de_gravar(self):
        self.fechar("2026-12-28T13:10")
        self.valor = 12.5
        with self.assertRaisesRegex(dia.PedidoInvalido, "2026-12-20 ainda não fechou"):
            self.fechar("2027-01-01T11:00", reabrir=[date(2026, 12, 19), date(2026, 12, 20)])
        self.assertEqual(self.ler()["versao"], 1, "nenhum dia é gravado quando um dos pedidos não vale")
        self.faltas = {"2026-12-19": ["O ONS não publicou a carga."]}
        with self.assertRaisesRegex(dia.PedidoInvalido, "2026-12-19 ainda tem lacuna: O ONS não publicou a carga."):
            self.fechar("2027-01-01T11:00", reabrir=[date(2026, 12, 19)])
        self.assertEqual(self.ler()["versao"], 1)

    def test_reabrir_pela_linha_de_comando(self):
        with mock.patch.object(dia, "fechar", return_value=[]) as f, mock.patch("builtins.print"):
            self.assertEqual(comando.principal(["fechar", "--commit", "abcdef1", "--reabrir", "2026-12-25", "--reabrir", "2026-12-26"]), 0)
        self.assertEqual(f.call_args.kwargs["reabrir"], [date(2026, 12, 25), date(2026, 12, 26)])
        with mock.patch.object(dia, "fechar", side_effect=dia.PedidoInvalido("2026-12-25 ainda não fechou")), mock.patch("sys.stderr", new_callable=io.StringIO) as saida:
            self.assertEqual(comando.principal(["fechar", "--commit", "abcdef1", "--reabrir", "2026-12-25"]), 1)
        self.assertIn("2026-12-25 ainda não fechou", saida.getvalue())

    def test_revisao_relevante_depois_da_terceira(self):
        self.fechar("2026-12-21T13:07")
        self.fechar("2027-01-20T13:07")
        self.revisar("2027-03-01T13:07", relevante="não")
        self.valor = 11.0
        self.assertEqual(self.fechar("2027-03-01T13:08"), [])
        self.revisar("2027-01-10T13:07")
        self.assertEqual(self.fechar("2027-03-01T13:08"), [], "a revisão já estava na versão 3")
        self.revisar("2027-03-01T13:07")
        self.assertEqual(self.fechar("2027-03-01T13:08"), ["2026-12-19"])
        self.assertEqual((self.ler()["versao"], self.ler()["anteriores"][-1]["mudou"]), (4, ["Corte eólico e solar: de 10,00 para 11,00 GWh."]))
        self.assertEqual(self.fechar("2027-03-01T14:08"), [])

    def test_revisao_antes_da_terceira_espera_o_calendario(self):
        self.fechar("2026-12-21T13:07")
        self.valor = 11.0
        self.revisar("2026-12-23T13:07")
        self.assertEqual(self.fechar("2026-12-23T13:08"), [])

    def test_revisao_que_nao_muda_a_pagina_nao_gera_versao(self):
        self.fechar("2026-12-21T13:07")
        self.fechar("2027-01-20T13:07")
        self.revisar("2027-03-01T13:07")
        self.assertEqual(self.fechar("2027-03-01T13:08"), [])

    def test_periodo_da_revisao(self):
        def pega(serie, primeiro, ultimo):
            r = pd.DataFrame([("2027-03-01", serie, primeiro, ultimo, "sim")], columns=["detectada_em", "serie", "primeiro_dia", "ultimo_dia", "relevante"])
            return dia.revisao_relevante(r, date(2026, 12, 19), "2027-01-20")

        self.assertTrue(pega("cortes-horario", "2026-12-01", "2026-12-05"), "o corte entra na faixa de 30 dias")
        self.assertTrue(pega("carga-horaria", "2026-09-19", "2026-09-19"), "a carga, nos 13 dias iguais")
        self.assertFalse(pega("carga-horaria", "2026-09-01", "2026-09-18"))
        self.assertFalse(pega("cortes-horario", "2026-12-20", "2026-12-31"))
        self.assertTrue(pega("ear-diario", "2018-01-01", "2018-12-31"), "a mesma data em dez anos")
        self.assertFalse(pega("ear-diario", "2018-01-01", "2018-06-30"))
        self.assertFalse(pega("ear-diario", "2015-01-01", "2015-12-31"))
        self.assertFalse(pega("ena-diario", "2026-12-19", "2026-12-19"), "a afluência não está na página")

    def test_series_da_pagina_existem_na_coleta(self):
        self.assertLessEqual(set(dia.SERIES_DA_PAGINA), {s.slug for s in series_do_coletor.SERIES})

    def test_lacuna_espera_sete_dias(self):
        self.faltas = {"2026-12-19": ["O ONS não publicou a carga."]}
        self.assertEqual(self.fechar("2026-12-25T21:37"), [])
        self.assertEqual(self.fechar("2026-12-26T13:07"), ["2026-12-19"])
        self.assertEqual(self.ler()["lacunas"], ["O ONS não publicou a carga."])
        self.faltas = {}
        self.fechar("2027-01-02T13:07")
        self.assertEqual((self.ler()["lacunas"], self.ler()["anteriores"][0]["mudou"]), ([], ["Faltava, e foi corrigido: O ONS não publicou a carga."]))

    def test_sem_resposta_da_fonte_o_dia_espera(self):
        self.faltas, self.situacao = {"2026-12-20": ["O ONS não publicou a carga."]}, "falha_nossa"
        self.assertEqual(self.fechar("2026-12-28T13:07"), ["2026-12-19"])
        conjuntos = {c: "2026-12-20" for c in dia.CONJUNTOS} | {"curva-carga": "2026-12-19"}
        with mock.patch.object(pagina, "contexto", lambda *_: pagina.Contexto(self.raiz, "abcdef1", "2026-12-28T13:07:00-03:00", tuple({"fonte": "ONS", "conjunto": c, "situacao": self.situacao, "cobre_ate": ate} for c, ate in conjuntos.items()), {})):
            self.assertEqual(dia.fechar(self.raiz, "abcdef1", as_("2026-12-28T13:07")), [])
            self.situacao = "nao_publicou"
        with mock.patch.object(pagina, "contexto", lambda *_: pagina.Contexto(self.raiz, "abcdef1", "2026-12-28T13:07:00-03:00", tuple({"fonte": "ONS", "conjunto": c, "situacao": self.situacao, "cobre_ate": ate} for c, ate in conjuntos.items()), {})):
            self.assertEqual([p.stem for p in dia.fechar(self.raiz, "abcdef1", as_("2026-12-28T13:07"))], ["2026-12-20"])


class Mudou(unittest.TestCase):
    def test_so_o_que_o_leitor_ve(self):
        a = json.loads(DIAS[0].read_text(encoding="utf-8"))
        # O arquivo do dia ganha versões novas: os valores do caso são fixos.
        for nome, valor in (("carga_media", 86.3), ("pld_medio", 57.31), ("horas_no_piso", 24)):
            a["indicadores"][nome]["valor"] = valor
        a["indicadores"]["energia_armazenada"]["referencia"]["mediana"] = 31.38
        a["graficos"]["cmo-e-pld"]["series"][0]["valores"][3] = 0.5
        b = copy.deepcopy(a)
        self.assertEqual(dia.mudou(a, b), [])
        b["indicadores"]["carga_media"]["valor"] += 0.0001
        self.assertEqual(dia.mudou(a, b), [], "menos de uma casa não aparece")
        b["indicadores"]["pld_medio"] |= {"valor": None}
        b["indicadores"]["horas_no_piso"]["valor"] = 20
        b["indicadores"]["energia_armazenada"]["referencia"]["mediana"] = 1234.5
        b["graficos"]["cmo-e-pld"]["series"][0]["valores"][3] = None
        self.assertEqual(
            dia.mudou(a, b),
            ["PLD médio: de 57,31 para sem valor.", "Horas no piso: de 24 para 20 horas.", "Energia armazenada, a mediana da faixa: de 31,38 para 1.234,50%.", "CMO e PLD, hora a hora: 1 hora mudou."],
        )


class Copia(unittest.TestCase):
    def test_montar_copia_sem_calcular(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz, destino = Path(pasta, "raiz"), Path(pasta, "destino")
            destino.mkdir()
            self.assertEqual(montar.copiar_dias(raiz, destino), [])
            shutil.copytree(leitura.RAIZ / "dias", raiz / "dias")
            self.assertEqual(len(montar.copiar_dias(raiz, destino)), len(DIAS))
            for p in DIAS:
                self.assertEqual((destino / "dia" / p.name).read_bytes(), p.read_bytes())


if __name__ == "__main__":
    unittest.main()
