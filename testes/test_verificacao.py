import json
import tempfile
import unittest
from datetime import datetime, timezone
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

    def test_atrasada(self):
        normal = v.montar(AGORA, {"ONS": v.DADO_NOVO}, None, 1)
        self.assertEqual(v.atrasada(normal, AGORA), [])
        falha = v.montar(AGORA, {"ONS": v.FALHA, "CCEE": v.SEM_ATUALIZACAO}, {"fontes": {"ONS": {"ultimo_dado_novo_em": "2026-12-20T09:00:00-03:00"}}}, 1)
        self.assertEqual(len(v.atrasada(falha, AGORA)), 1)
        self.assertIn("ONS", v.atrasada(falha, AGORA)[0])
        velho = v.montar(AGORA, {"ONS": v.SEM_ATUALIZACAO}, {"fontes": {"ONS": {"ultimo_dado_novo_em": "2026-12-18T21:00:00-03:00"}}}, 1)
        self.assertIn("36 horas", v.atrasada(velho, AGORA)[0])


if __name__ == "__main__":
    unittest.main()
