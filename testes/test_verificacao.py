import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from coletor import verificacao as v

# Todos os instantes em horário de Brasília (UTC-3); o UTC vai entre parênteses nos comentários.
BR = timezone(timedelta(hours=-3))


def br(ano, mes, dia, hora, minuto):
    return datetime(ano, mes, dia, hora, minuto, tzinfo=BR)


AGORA = br(2026, 12, 20, 13, 9)  # 13h09 (16h09 UTC)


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
            # Janela das 21h37 (00h37 UTC) sem novidade: grava a verificação e mantém o último dado novo.
            depois = br(2026, 12, 20, 21, 40)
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

    def test_prazo_17h07_e_1h37(self):
        # Prazo: última tentativa agendada mais 1 h. Janela das 13h07: 16h07 + 1 h = 17h07 (20h07 UTC).
        # Janela das 21h37: 0h37 + 1 h = 1h37 (04h37 UTC).
        self.assertEqual(v.prazo(v.inicio(date(2026, 12, 20), "13h")), br(2026, 12, 20, 17, 7))
        self.assertEqual(v.prazo(v.inicio(date(2026, 12, 20), "21h30")), br(2026, 12, 21, 1, 37))
        # Até 17h06 (20h06 UTC), a janela das 13h07 ainda está no prazo: a vencida é a das 21h37 da véspera.
        self.assertEqual(v.janela_vencida(br(2026, 12, 20, 17, 6)), br(2026, 12, 19, 21, 37))
        self.assertEqual(v.janela_vencida(br(2026, 12, 20, 17, 7)), br(2026, 12, 20, 13, 7))
        self.assertEqual(v.janela_vencida(br(2026, 12, 21, 1, 36)), br(2026, 12, 20, 13, 7))
        self.assertEqual(v.janela_vencida(br(2026, 12, 21, 1, 37)), br(2026, 12, 20, 21, 37))

    def test_falha_so_conta_depois_de_17h07_ou_1h37(self):
        antes = {"fontes": {"ONS": {"ultimo_dado_novo_em": "2026-12-20T09:00:00-03:00"}}}
        # Falha na primeira tentativa, 13h09 (16h09 UTC): as de 14h07, 15h07 e 16h07 ainda podem passar.
        falha = v.montar(AGORA, {"ONS": v.FALHA, "CCEE": v.SEM_ATUALIZACAO}, antes, 1)
        self.assertEqual(v.atrasada(falha, AGORA), [])
        self.assertEqual(v.atrasada(falha, br(2026, 12, 20, 17, 6)), [])
        depois = v.atrasada(falha, br(2026, 12, 20, 17, 7))
        self.assertEqual(len(depois), 1)
        self.assertIn("ONS", depois[0])
        # Falha na última tentativa, 16h09 (19h09 UTC): conta no mesmo prazo, 17h07 (20h07 UTC).
        ultima = v.montar(br(2026, 12, 20, 16, 9), {"ONS": v.FALHA}, antes, 4)
        self.assertEqual(v.atrasada(ultima, br(2026, 12, 20, 16, 10)), [])
        self.assertEqual(len(v.atrasada(ultima, br(2026, 12, 20, 17, 8))), 1)
        # Janela das 21h37: última tentativa à 0h37 (03h37 UTC), prazo à 1h37 (04h37 UTC).
        noite = v.montar(br(2026, 12, 20, 21, 39), {"ONS": v.FALHA}, antes, 1)
        self.assertEqual(noite["janela"], "21h30")
        self.assertEqual(v.atrasada(noite, br(2026, 12, 21, 1, 36)), [])
        self.assertEqual(len(v.atrasada(noite, br(2026, 12, 21, 1, 37))), 1)

    def test_janela_das_21h37_sem_verificacao_so_conta_a_partir_de_1h37(self):
        # Última verificação às 13h09 de 20/12 (16h09 UTC); a janela das 21h37 não rodou.
        registro = v.montar(AGORA, {"ONS": v.DADO_NOVO}, None, 1)
        self.assertEqual(v.atrasada(registro, br(2026, 12, 21, 1, 36)), [])
        motivos = v.atrasada(registro, br(2026, 12, 21, 1, 37))
        self.assertEqual(len(motivos), 1)
        self.assertIn("nenhuma verificação da janela de 2026-12-20T21:37:00-03:00", motivos[0])

    def test_proxima_tentativa_agendada(self):
        # 13h09 → 14h07; 16h09, depois da última tentativa da tarde → 21h37; 21h39 → 22h37;
        # 0h39, depois da última da noite → 13h07 do mesmo dia.
        self.assertEqual(v.proxima_tentativa(br(2026, 12, 20, 13, 9)), br(2026, 12, 20, 14, 7))
        self.assertEqual(v.proxima_tentativa(br(2026, 12, 20, 16, 9)), br(2026, 12, 20, 21, 37))
        self.assertEqual(v.proxima_tentativa(br(2026, 12, 20, 21, 39)), br(2026, 12, 20, 22, 37))
        self.assertEqual(v.proxima_tentativa(br(2026, 12, 21, 0, 39)), br(2026, 12, 21, 13, 7))
        registro = v.montar(AGORA, {"ONS": v.FALHA}, None, 1)
        self.assertEqual(registro["proxima_tentativa_em"], "2026-12-20T14:07:00-03:00")

    def test_36_horas_sem_dado_novo(self):
        velho = v.montar(AGORA, {"ONS": v.SEM_ATUALIZACAO}, {"fontes": {"ONS": {"ultimo_dado_novo_em": "2026-12-18T21:00:00-03:00"}}}, 1)
        self.assertEqual(len(v.atrasada(velho, AGORA)), 1)
        self.assertIn("36 horas", v.atrasada(velho, AGORA)[0])

if __name__ == "__main__":
    unittest.main()


def execucao(quando, ator="asymptora-agenda[bot]", evento="workflow_dispatch"):
    return {
        "created_at": quando.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "event": evento,
        "triggering_actor": {"login": ator},
    }


class TestAgendador(unittest.TestCase):
    def test_em_dia_as_18h23_e_as_2h53(self):
        # A última tentativa de cada janela, 16h07 e 0h37, vista 2h16 depois.
        self.assertIsNone(v.agendador_parado([execucao(br(2026, 12, 20, 16, 7))], br(2026, 12, 20, 18, 23)))
        self.assertIsNone(v.agendador_parado([execucao(br(2026, 12, 21, 0, 37))], br(2026, 12, 21, 2, 53)))

    def test_conferencia_atrasada_do_github_nao_e_agendador_parado(self):
        # 25/12/2026 (#29): a conferência das 5h53 UTC rodou às 12h41 UTC, 9 h
        # depois da última tentativa e antes da primeira da janela seguinte.
        self.assertIsNone(v.agendador_parado([execucao(br(2026, 12, 25, 0, 37))], br(2026, 12, 25, 9, 41)))
        self.assertIsNone(v.agendador_parado([execucao(br(2026, 12, 25, 0, 37))], br(2026, 12, 25, 13, 6)))

    def test_parado_quando_a_ultima_janela_passou_sem_disparo(self):
        # Às 18h23 (21h23 UTC), a última foi a 0h37 (3h37 UTC): o Worker parou.
        motivo = v.agendador_parado([execucao(br(2026, 12, 20, 0, 37))], br(2026, 12, 20, 18, 23))
        self.assertIn("há 17 h", motivo)

    def test_so_conta_o_worker(self):
        outras = [
            execucao(br(2026, 12, 20, 16, 7), ator="higorcazuza81"),
            execucao(br(2026, 12, 20, 16, 7), evento="schedule"),
        ]
        self.assertIn("nenhuma coleta", v.agendador_parado(outras, br(2026, 12, 20, 18, 23)))
        self.assertIn("nenhuma coleta", v.agendador_parado([], br(2026, 12, 20, 18, 23)))

    def test_vale_a_mais_recente(self):
        execucoes = [execucao(br(2026, 12, 19, 16, 7)), execucao(br(2026, 12, 20, 15, 7))]
        self.assertIsNone(v.agendador_parado(execucoes, br(2026, 12, 20, 18, 23)))
