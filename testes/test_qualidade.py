"""Qualidade: o que se marca, o que se resolve, e a carga líquida sem uma parcela."""

import csv
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from coletor import agregacao as ag
from coletor import conferencia, qualidade, saida
from coletor import fontes as f
from coletor import series as s
from coletor.fontes import SUBSISTEMAS

BR = timezone(timedelta(hours=-3))
DIAS = [date(2026, 12, d) for d in range(1, 16)]
ALVO = date(2026, 12, 8)


def horas(dia, n=24):
    return [datetime(dia.year, dia.month, dia.day, h) for h in range(n)]


def geracao(sem=(), mmgd=5000.0, horas_mmgd=24):
    """Quinze dias; no ALVO faltam os pares de `sem`, ou muda a MMGD."""
    linhas = []
    for dia in DIAS:
        for sub in SUBSISTEMAS:
            for fonte, valor in (("eolica", 900.0), ("solar", 600.0), ("mmgd", 5000.0)):
                if dia == ALVO and (fonte, sub) in sem:
                    continue
                mudou = dia == ALVO and fonte == "mmgd"
                linhas += [
                    {"instante": i, "subsistema": sub, "fonte": fonte, "geracao_mwmed": mmgd if mudou else valor}
                    for i in horas(dia, horas_mmgd if mudou else 24)
                ]
    return linhas


def carga():
    return [{"instante": i, "subsistema": sub, "carga_mwmed": 20000.0} for dia in DIAS for sub in SUBSISTEMAS for i in horas(dia)]


#: A hidráulica que fecha a geração de geracao(), de 26.000 MWmed, com a carga de carga(), de 80.000.
RESTO = [{"instante": i, "subsistema": "SE", "fonte": "hidraulica", "geracao_mwmed": 54000.0} for d in DIAS for i in horas(d)]


def liquida(linhas):
    faltas = conferencia.faltas_da_geracao(linhas, ag.PARCELAS)
    return {(l["instante"], l["subsistema"]): l for l in ag.carga_liquida(carga(), linhas, faltas)}


class CargaLiquida(unittest.TestCase):
    def test_dias_completos_nao_mudam(self):
        linhas = liquida(geracao())
        self.assertEqual({l["carga_liquida_mwmed"] for (_, sub), l in linhas.items() if sub != "SIN"}, {13500.0})
        self.assertEqual({l["carga_liquida_mwmed"] for (_, sub), l in linhas.items() if sub == "SIN"}, {4 * 13500.0})

    def test_parcela_ausente_num_subsistema_esvazia_ele_e_o_sin(self):
        linhas = liquida(geracao(sem=[("solar", "S")]))
        meio_dia = datetime(2026, 12, 8, 12)
        self.assertIsNone(linhas[meio_dia, "S"]["solar_mwmed"], "sem dado não é zero")
        for sub in ("S", "SIN"):
            self.assertIsNone(linhas[meio_dia, sub]["carga_liquida_mwmed"])
            self.assertIsNone(linhas[meio_dia, sub]["rampa_mw_h"])
        self.assertEqual(linhas[meio_dia, "NE"]["carga_liquida_mwmed"], 13500.0)
        self.assertEqual(linhas[meio_dia, "S"]["carga_mwmed"], 20000.0, "a carga continua publicada")
        # A primeira rampa do dia seguinte depende da última hora do dia vazio.
        self.assertIsNone(linhas[datetime(2026, 12, 9, 0), "S"]["rampa_mw_h"])
        self.assertEqual(linhas[datetime(2026, 12, 9, 1), "S"]["rampa_mw_h"], 0.0)

    def test_parcela_muito_baixa_esvazia_e_mantem_o_valor_da_fonte(self):
        # 09/11/2024: a MMGD veio com 1% do normal.
        linha = liquida(geracao(mmgd=50.0))[datetime(2026, 12, 8, 12), "SE"]
        self.assertEqual((linha["mmgd_mwmed"], linha["carga_liquida_mwmed"]), (50.0, None))

    def test_horas_que_faltam_esvaziam_so_elas(self):
        linhas = liquida(geracao(horas_mmgd=20))
        self.assertEqual(linhas[datetime(2026, 12, 8, 19), "SE"]["carga_liquida_mwmed"], 13500.0)
        self.assertIsNone(linhas[datetime(2026, 12, 8, 20), "SE"]["carga_liquida_mwmed"])

    def test_subsistema_que_nunca_teve_a_fonte_conta_zero(self):
        linhas = [l for l in geracao() if (l["fonte"], l["subsistema"]) != ("solar", "N")]
        self.assertEqual(liquida(linhas)[datetime(2026, 12, 8, 12), "N"]["carga_liquida_mwmed"], 14100.0)


class Tabela(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name)
        self.quando = datetime(2026, 12, 16, 13, 10, tzinfo=BR)

    def atualizar(self):
        self.quando += timedelta(days=1)
        qualidade.atualizar(self.raiz, self.quando, {2026})
        return qualidade.ler(self.raiz, 2026)

    def cmo(self, valores):
        linhas = [{"instante": i, "subsistema": sub, "cmo_rs_mwh": valores.get((i, sub), 100.0), "meias_horas": 2} for d in DIAS for sub in SUBSISTEMAS for i in horas(d)]
        saida.gravar(self.raiz, s.CMO_HORARIO, 2026, linhas)

    def test_ausente_parcial_e_por_subsistema(self):
        saida.gravar(self.raiz, s.GERACAO_HORARIA, 2026, geracao(sem=[("solar", "S")], mmgd=50.0))
        visto = [(l["data"], l["grandeza"], l["situacao"], l["motivo"], l["valor"], l["referencia"]) for l in self.atualizar()]
        self.assertEqual(
            visto,
            [("2026-12-08", "geracao mmgd", "parcial", "valor baixo", "200", "20000"), ("2026-12-08", "geracao solar S", "ausente", "sem dados", "", "600")],
        )

    def test_cmo_muito_alto_e_marcado_e_nao_removido(self):
        # 10/10/2020, 22h, Norte: R$ 27.472,44/MWh.
        pico = datetime(2026, 12, 8, 22)
        self.cmo({(pico, "N"): 27472.44, (pico, "SE"): -5.0})
        (linha,) = self.atualizar()
        self.assertEqual((linha["grandeza"], linha["situacao"], linha["valor"], linha["referencia"]), ("cmo N", "suspeito", "27472.44", "10000"))
        self.assertIn(27472.44, [l["cmo_rs_mwh"] for l in saida.ler(self.raiz, s.CMO_HORARIO, 2026)])

    def test_reservatorio_do_norte_acima_de_105_nao_e_suspeito(self):
        def ear(valor):
            return [{"data": d, "subsistema": sub, "ear_max_mwmes": 100.0, "ear_mwmes": 1.0, "ear_percentual": valor if (d, sub) == (ALVO, "N") else 109.0} for d in DIAS for sub in SUBSISTEMAS]

        saida.gravar(self.raiz, s.EAR_DIARIO, 2026, ear(112.4969))
        self.assertEqual(self.atualizar(), [])
        saida.gravar(self.raiz, s.EAR_DIARIO, 2026, ear(130.0))
        self.assertEqual([l["motivo"] for l in self.atualizar()], ["acima do máximo"])

    def test_dia_incoerente_e_marcado_na_tabela_e_na_serie(self):
        # 06 a 08/07/2018, NE: 30,3% entre dias de 39%.
        errados = {ALVO, ALVO + timedelta(days=1)}
        linhas = [{"data": d, "subsistema": sub, "ear_max_mwmes": 100.0, "ear_mwmes": 1.0, "ear_percentual": 30.3 if d in errados and sub == "NE" else 39.0} for d in DIAS for sub in SUBSISTEMAS]
        saida.gravar(self.raiz, s.EAR_DIARIO, 2026, linhas)
        visto = [(l["data"], l["grandeza"], l["situacao"], l["motivo"], l["valor"], l["referencia"]) for l in self.atualizar()]
        self.assertEqual(visto, [(str(d), "ear NE", "suspeito", "fora do nível dos dias vizinhos", "30.3", "39") for d in sorted(errados)])
        qualidade.marcar_series(self.raiz, [2026])
        gravadas = saida.ler(self.raiz, s.EAR_DIARIO, 2026)
        self.assertEqual({(l["data"], l["subsistema"], l["ear_percentual"]) for l in gravadas if l["qualidade"] == "suspeito"}, {(d, "NE", 30.3) for d in errados})

    def test_so_a_hora_acima_do_pico_e_marcada(self):
        linhas = geracao()
        for l in linhas:
            if (l["instante"], l["subsistema"], l["fonte"]) == (datetime(2026, 12, 8, 12), "NE", "solar"):
                l["geracao_mwmed"] = 6000.0
        saida.gravar(self.raiz, s.GERACAO_HORARIA, 2026, linhas)
        self.assertEqual([(l["grandeza"], l["motivo"], l["valor"], l["referencia"]) for l in self.atualizar()], [("geracao solar NE", "acima do pico dos dias vizinhos", "6000", "600")])
        self.assertEqual({k for k, v in self.marcas(s.GERACAO_HORARIA).items() if v == "suspeito"}, {(datetime(2026, 12, 8, 12), "NE", "solar")})

    def test_dia_corrigido_e_resolvido_e_a_linha_fica(self):
        saida.gravar(self.raiz, s.GERACAO_HORARIA, 2026, geracao(mmgd=50.0))
        primeira = self.atualizar()[0]
        self.assertEqual(self.atualizar(), [primeira], "sem mudança, a tabela não muda")
        saida.gravar(self.raiz, s.GERACAO_HORARIA, 2026, geracao())
        resolvida = self.atualizar()[0]
        self.assertEqual(resolvida, primeira | {"resolvido_em": self.quando.isoformat(timespec="seconds")})
        # Se a falta volta, é um caso novo.
        saida.gravar(self.raiz, s.GERACAO_HORARIA, 2026, geracao(mmgd=50.0))
        self.assertEqual([bool(l["resolvido_em"]) for l in self.atualizar()], [True, False])

    def marcas(self, serie):
        qualidade.marcar_series(self.raiz, [2026])
        return {(l["instante"], l["subsistema"], l.get("fonte")): l["qualidade"] for l in saida.ler(self.raiz, serie, 2026)}

    def test_coluna_da_geracao(self):
        linhas = geracao(sem=[("solar", "S")], mmgd=50.0)
        next(l for l in linhas if l["instante"] == datetime(2026, 12, 3, 19) and (l["fonte"], l["subsistema"]) == ("solar", "NE"))["geracao_mwmed"] = -0.156
        saida.gravar(self.raiz, s.GERACAO_HORARIA, 2026, linhas)
        marcas = self.marcas(s.GERACAO_HORARIA)
        self.assertEqual({k[0].date() for k, v in marcas.items() if v == "parcial"}, {ALVO})
        self.assertEqual({k[2] for k, v in marcas.items() if v == "parcial"}, {"mmgd"})
        self.assertEqual([k for k, v in marcas.items() if v == "suspeito"], [(datetime(2026, 12, 3, 19), "NE", "solar")])
        self.assertEqual(qualidade.marcar_series(self.raiz, [2026]), [], "sem mudança, nada é regravado")

    def test_carga_que_nao_fecha_com_a_geracao_e_parcial(self):
        linhas = geracao() + RESTO
        errada = [l | {"carga_mwmed": 10000.0} if l["instante"].date() == ALVO and l["subsistema"] == "N" else l for l in carga()]
        saida.gravar(self.raiz, s.GERACAO_HORARIA, 2026, linhas)
        saida.gravar(self.raiz, s.CARGA_HORARIA, 2026, errada)
        saida.gravar(self.raiz, s.CARGA_LIQUIDA_HORARIA, 2026, ag.carga_liquida(errada, linhas, {}))
        (linha,) = self.atualizar()
        self.assertEqual(
            [linha[c] for c in ("data", "conjunto", "grandeza", "situacao", "motivo", "valor", "referencia")],
            ["2026-12-08", "curva-carga", "carga e geracao", "parcial", "não fecham", "10000", "5000"],
        )
        do_dia = {(i, sub) for i in horas(ALVO) for sub in SUBSISTEMAS}
        self.assertEqual({k[:2] for k, v in self.marcas(s.CARGA_HORARIA).items() if v == "parcial"}, do_dia, "não se sabe em que submercado está o erro")
        self.assertEqual({k[:2] for k, v in self.marcas(s.CARGA_LIQUIDA_HORARIA).items() if v == "parcial"}, do_dia | {(i, "SIN") for i in horas(ALVO)})
        self.assertEqual(set(self.marcas(s.GERACAO_HORARIA).values()), {"completo"})
        # A fonte corrige, e a linha fica com a data.
        saida.gravar(self.raiz, s.CARGA_HORARIA, 2026, carga())
        self.assertTrue(self.atualizar()[0]["resolvido_em"])

    def test_coluna_da_carga_liquida_segue_as_parcelas(self):
        linhas = geracao(sem=[("solar", "S")]) + RESTO
        next(l for l in linhas if l["instante"] == datetime(2026, 12, 3, 19) and (l["fonte"], l["subsistema"]) == ("solar", "NE"))["geracao_mwmed"] = -0.156
        saida.gravar(self.raiz, s.CARGA_HORARIA, 2026, carga())
        saida.gravar(self.raiz, s.GERACAO_HORARIA, 2026, linhas)
        saida.gravar(self.raiz, s.CARGA_LIQUIDA_HORARIA, 2026, ag.carga_liquida(carga(), linhas, conferencia.faltas_da_geracao(linhas, ag.PARCELAS)))
        marcas = {k[:2]: v for k, v in self.marcas(s.CARGA_LIQUIDA_HORARIA).items() if v != "completo"}
        esperado = {(i, sub): "parcial" for i in horas(ALVO) for sub in ("S", "SIN")}
        self.assertEqual(marcas, esperado | {(datetime(2026, 12, 3, 19), sub): "suspeito" for sub in ("NE", "SIN")})

    def test_mes_de_cortes_sem_arquivo(self):
        destino = self.raiz / "manifesto/ons" / f"{f.CORTE_EOLICA.id}.json"
        destino.parent.mkdir(parents=True)
        destino.write_text(json.dumps({"arquivos": {f"RESTRICAO_2026_{m:02d}.parquet": {} for m in (1, 2, 4)}}), encoding="utf-8")
        (linha,) = self.atualizar()
        self.assertEqual((linha["data"], linha["grandeza"], linha["motivo"]), ("2026-03-01", "cortes eolica", "sem o arquivo do mês"))

    def test_corte_sem_a_energia_final_e_parcial(self):
        def linha(hora, final):
            return {"instante": datetime(2026, 12, 10, hora), "subsistema": "NE", "fonte": "solar", "razao": "ENE", "energia_nao_gerada_mwh": 5.0, "energia_nao_gerada_final_mwh": final}

        saida.gravar(self.raiz, s.CORTES_HORARIO, 2026, [linha(10, 4.0), linha(11, None)])
        qualidade.marcar_series(self.raiz, [2026])
        self.assertEqual([l["qualidade"] for l in saida.ler(self.raiz, s.CORTES_HORARIO, 2026)], ["completo", "parcial"])
        (marca,) = qualidade.cortes_sem_valor(self.raiz, 2026)
        self.assertEqual((marca.data, marca.conjunto, marca.grandeza, marca.situacao, marca.valor, marca.referencia), ("2026-12-10", f.CORTE_SOLAR.id, "cortes finais solar NE", "parcial", 1, 2))

    def test_anos_a_refazer(self):
        (self.raiz / ".bruto").mkdir()
        (self.raiz / ".bruto/resumo.json").write_text(json.dumps({"anos": [2023]}), encoding="utf-8")
        self.assertEqual(qualidade.anos_a_refazer(self.raiz, datetime(2027, 1, 5, 13, tzinfo=BR)), {2023, 2026, 2027})

    def test_cabecalho_com_licenca(self):
        self.cmo({(datetime(2026, 12, 8, 22), "N"): 20000.0})
        self.atualizar()
        texto = qualidade.caminho(self.raiz, 2026).read_text(encoding="utf-8")
        self.assertIn("CC BY 4.0", texto)
        self.assertEqual(next(csv.reader(l for l in texto.splitlines() if not l.startswith("#"))), qualidade.COLUNAS)


if __name__ == "__main__":
    unittest.main()
