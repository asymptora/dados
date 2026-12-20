import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from coletor import verificacao as v

AGORA = datetime(2026, 12, 20, 16, 9, tzinfo=timezone.utc)  # 13h09 de Brasília


class TestResultados(unittest.TestCase):
    def test_ons(self):
        self.assertEqual(v.resultado_ons({"mudou": True}, "0"), v.DADO_NOVO)
        self.assertEqual(v.resultado_ons({"mudou": False}, "10"), v.SEM_ATUALIZACAO)
        self.assertEqual(v.resultado_ons({"mudou": False, "erro": {"tipo": "rede"}}, "4"), v.FALHA)
        self.assertEqual(v.resultado_ons(None, None), v.FALHA, "sem resumo: a coleta quebrou")

    def test_ccee_e_aneel(self):
        self.assertEqual(v.resultado_ccee({"mudou": True}), v.DADO_NOVO)
        self.assertEqual(v.resultado_ccee({"mudou": False, "erro": "URLError"}), v.FALHA)
        self.assertEqual(v.resultado_aneel({"no_ar": True}), v.SEM_ATUALIZACAO)
        self.assertEqual(v.resultado_aneel({"no_ar": False}), v.FALHA)
        self.assertEqual(v.resultado_aneel(None, {"mudou": True}), v.DADO_NOVO)

    def test_geral(self):
        self.assertEqual(v.geral({"ONS": v.DADO_NOVO, "CCEE": v.FALHA}), v.FALHA)
        self.assertEqual(v.geral({"ONS": v.SEM_ATUALIZACAO, "CCEE": v.DADO_NOVO}), v.DADO_NOVO)
        self.assertEqual(v.geral({"ONS": v.SEM_ATUALIZACAO}), v.SEM_ATUALIZACAO)


class TestRegistro(unittest.TestCase):
    def test_grava_sempre_e_guarda_o_ultimo_dado_novo(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            r1 = v.registrar(raiz, AGORA, {"ONS": v.DADO_NOVO, "CCEE": v.SEM_ATUALIZACAO, "ANEEL": v.SEM_ATUALIZACAO}, 1)
            self.assertEqual(r1["janela"], "13h")
            self.assertEqual(r1["verificada_em"], "2026-12-20T13:09:00-03:00")
            self.assertEqual(r1["ultimo_dado_novo_em"], "2026-12-20T13:09:00-03:00")
            # Janela das 21h37 sem novidade: grava a verificação e mantém o último dado novo.
            depois = datetime(2026, 12, 21, 0, 40, tzinfo=timezone.utc)
            r2 = v.registrar(raiz, depois, {"ONS": v.SEM_ATUALIZACAO, "CCEE": v.SEM_ATUALIZACAO, "ANEEL": v.SEM_ATUALIZACAO}, 1)
            self.assertEqual(r2["janela"], "21h30")
            self.assertEqual(r2["resultado"], v.SEM_ATUALIZACAO)
            self.assertEqual(r2["verificada_em"], "2026-12-20T21:40:00-03:00")
            self.assertEqual(r2["ultimo_dado_novo_em"], "2026-12-20T13:09:00-03:00")
            self.assertEqual(r2["fontes"]["ONS"]["ultimo_dado_novo_em"], "2026-12-20T13:09:00-03:00")
            salvo = json.loads((raiz / "estado" / "verificacao.json").read_text(encoding="utf-8"))
            self.assertEqual(salvo, r2)
            # A coleta semanal da ANEEL atualiza só a ANEEL.
            r3 = v.registrar(raiz, depois, {"ANEEL": v.DADO_NOVO}, None)
            self.assertEqual(r3["fontes"]["ONS"], r2["fontes"]["ONS"])
            self.assertEqual(r3["fontes"]["ANEEL"]["resultado"], v.DADO_NOVO)

    def test_semente_dos_estados_existentes(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "estado").mkdir()
            (raiz / "estado" / "coleta.json").write_text(json.dumps({"coleta": {"concluida_em": "2026-12-19T19:23:13-03:00"}}), encoding="utf-8")
            (raiz / "estado" / "ccee.json").write_text(json.dumps({"arquivos": {"a": {"coletado_em": "2026-12-20T08:48:13-03:00"}, "b": {"coletado_em": "2026-12-18T08:00:00-03:00"}}}), encoding="utf-8")
            r = v.registrar(raiz, AGORA, {"ONS": v.SEM_ATUALIZACAO, "CCEE": v.SEM_ATUALIZACAO, "ANEEL": v.SEM_ATUALIZACAO}, 1)
            self.assertEqual(r["fontes"]["ONS"]["ultimo_dado_novo_em"], "2026-12-19T19:23:13-03:00")
            self.assertEqual(r["fontes"]["CCEE"]["ultimo_dado_novo_em"], "2026-12-20T08:48:13-03:00")
            self.assertIsNone(r["fontes"]["ANEEL"]["ultimo_dado_novo_em"])
            self.assertEqual(r["ultimo_dado_novo_em"], "2026-12-20T08:48:13-03:00")
            self.assertEqual(v.atrasada(r, AGORA), [])

    def test_prazo_da_janela(self):
        # Última tentativa agendada mais 1 h: 19h07 + 1 h e 03h37 + 1 h, em UTC.
        self.assertEqual(v.prazo(v.inicio(date(2026, 12, 20), "13h")), datetime(2026, 12, 20, 20, 7, tzinfo=timezone.utc))
        self.assertEqual(v.prazo(v.inicio(date(2026, 12, 20), "21h30")), datetime(2026, 12, 21, 4, 37, tzinfo=timezone.utc))
        # Antes de 20h07 UTC, a janela das 13h07 ainda está no prazo: a vencida é a das 21h37 da véspera.
        self.assertEqual(v.janela_vencida(datetime(2026, 12, 20, 20, 6, tzinfo=timezone.utc)), datetime(2026, 12, 20, 0, 37, tzinfo=timezone.utc))
        self.assertEqual(v.janela_vencida(datetime(2026, 12, 20, 20, 7, tzinfo=timezone.utc)), datetime(2026, 12, 20, 16, 7, tzinfo=timezone.utc))
        self.assertEqual(v.janela_vencida(datetime(2026, 12, 21, 4, 36, tzinfo=timezone.utc)), datetime(2026, 12, 20, 16, 7, tzinfo=timezone.utc))
        self.assertEqual(v.janela_vencida(datetime(2026, 12, 21, 4, 37, tzinfo=timezone.utc)), datetime(2026, 12, 21, 0, 37, tzinfo=timezone.utc))

    def test_falha_so_conta_depois_do_prazo(self):
        antes = {"fontes": {"ONS": {"ultimo_dado_novo_em": "2026-12-20T09:00:00-03:00"}}}
        # Falha na primeira tentativa (13h09): as tentativas de 14h07, 15h07 e 16h07 ainda podem passar.
        falha = v.montar(AGORA, {"ONS": v.FALHA, "CCEE": v.SEM_ATUALIZACAO}, antes, 1)
        self.assertEqual(v.atrasada(falha, AGORA), [])
        self.assertEqual(v.atrasada(falha, datetime(2026, 12, 20, 20, 6, tzinfo=timezone.utc)), [])
        depois = v.atrasada(falha, datetime(2026, 12, 20, 20, 7, tzinfo=timezone.utc))
        self.assertEqual(len(depois), 1)
        self.assertIn("ONS", depois[0])
        # A última tentativa (16h07) também falhou: conta no mesmo prazo, 20h07 UTC.
        ultima = v.montar(datetime(2026, 12, 20, 19, 9, tzinfo=timezone.utc), {"ONS": v.FALHA}, antes, 4)
        self.assertEqual(v.atrasada(ultima, datetime(2026, 12, 20, 19, 10, tzinfo=timezone.utc)), [])
        self.assertEqual(len(v.atrasada(ultima, datetime(2026, 12, 20, 20, 8, tzinfo=timezone.utc))), 1)
        # Na janela das 21h37, a última tentativa é às 03h37 UTC: prazo às 04h37 UTC.
        noite = v.montar(datetime(2026, 12, 21, 0, 39, tzinfo=timezone.utc), {"ONS": v.FALHA}, antes, 1)
        self.assertEqual(noite["janela"], "21h30")
        self.assertEqual(v.atrasada(noite, datetime(2026, 12, 21, 4, 36, tzinfo=timezone.utc)), [])
        self.assertEqual(len(v.atrasada(noite, datetime(2026, 12, 21, 4, 37, tzinfo=timezone.utc))), 1)

    def test_janela_sem_verificacao_so_conta_depois_do_prazo(self):
        # Última verificação às 13h09 de 20/12; a janela das 21h37 não rodou.
        registro = v.montar(AGORA, {"ONS": v.DADO_NOVO}, None, 1)
        self.assertEqual(v.atrasada(registro, datetime(2026, 12, 21, 4, 36, tzinfo=timezone.utc)), [])
        motivos = v.atrasada(registro, datetime(2026, 12, 21, 4, 37, tzinfo=timezone.utc))
        self.assertEqual(len(motivos), 1)
        self.assertIn("nenhuma verificação da janela de 2026-12-20T21:37:00-03:00", motivos[0])

    def test_36_horas_sem_dado_novo(self):
        velho = v.montar(AGORA, {"ONS": v.SEM_ATUALIZACAO}, {"fontes": {"ONS": {"ultimo_dado_novo_em": "2026-12-18T21:00:00-03:00"}}}, 1)
        self.assertEqual(len(v.atrasada(velho, AGORA)), 1)
        self.assertIn("36 horas", v.atrasada(velho, AGORA)[0])

if __name__ == "__main__":
    unittest.main()
