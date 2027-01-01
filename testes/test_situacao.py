"""A situação de cada conjunto: o que aconteceu e de quem é a falha."""

import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from coletor import conferencia, distribuicao, estado, falhas, saida
from coletor import fontes as f
from coletor import series as s
from coletor import situacao as sit

BR = timezone(timedelta(hours=-3))
REDE = {"tipo": falhas.REDE, "mensagem": "sem resposta"}
ESQUEMA = {"tipo": falhas.ESQUEMA, "mensagem": "colunas ausentes"}


def br(dia, hora, minuto):
    return datetime(2026, 12, dia, hora, minuto, tzinfo=BR)


class Motivo(unittest.TestCase):
    def test_o_motivo_vai_para_a_tela_com_acento(self):
        dia = date(2026, 12, 25)
        for suspeita, texto in {
            conferencia.Suspeita(dia, "geracao hidraulica", "ausente", 0, None, 49471.4): "geração hidráulica sem dados",
            conferencia.Suspeita(dia, "geracao mmgd", "ausente", 0, None, 13104.1): "geração de MMGD sem dados",
            conferencia.Suspeita(dia, "geracao solar N", "ausente", 0, None, 1.1): "geração solar no N sem dados",
            conferencia.Suspeita(dia, "cmo SE", "ausente", 0, None, 8.3): "CMO do SE/CO sem dados",
            conferencia.Suspeita(dia, "carga NE", "horas", 23, 14000.0, 14100.0): "carga do NE com 23 de 24 horas",
            conferencia.Suspeita(dia, "geracao termica", "nivel", 24, 1957.5, 8763.3): "geração térmica em 22% da mediana dos dias vizinhos",
            conferencia.Suspeita(dia, "carga e geracao", "balanco", 23, 49186.5, None): "carga e geração com diferença de até 49,2 GW",
        }.items():
            with self.subTest(suspeita.grandeza):
                self.assertEqual(sit.motivo_para_a_tela(suspeita), texto)


class Decidir(unittest.TestCase):
    def caso(self, cobre="2026-12-25", esperado="2026-12-25", falha=None, incompleto=None, resta=True, respostas=1):
        return sit.decidir(cobre, esperado, falha, incompleto, resta, respostas)

    def test_as_seis_situacoes(self):
        self.assertEqual(self.caso(), (sit.EM_DIA, None))
        self.assertEqual(self.caso(cobre="2026-12-24"), (sit.AGUARDANDO, "a fonte respondeu sem o dia 25/12/2026"))
        self.assertEqual(self.caso(cobre="2026-12-24", resta=False)[0], sit.NAO_PUBLICOU)
        self.assertEqual(self.caso(incompleto="nuclear sem linhas"), (sit.INCOMPLETO, "nuclear sem linhas"))
        self.assertEqual(self.caso(cobre="2026-12-24", falha=REDE, resta=False, respostas=0), (sit.FORA_DO_AR, "sem resposta"))
        self.assertEqual(self.caso(falha=ESQUEMA), (sit.FALHA_NOSSA, "colunas ausentes"))

    def test_sem_resposta_antes_da_ultima_tentativa_ainda_espera(self):
        self.assertEqual(self.caso(cobre="2026-12-24", falha=REDE, respostas=0)[0], sit.AGUARDANDO)

    def test_uma_resposta_na_janela_basta_para_nao_dizer_fora_do_ar(self):
        self.assertEqual(self.caso(cobre="2026-12-24", falha=REDE, resta=False, respostas=1)[0], sit.NAO_PUBLICOU)

    def test_dia_esperado_ja_coletado_continua_em_dia_sem_resposta(self):
        self.assertEqual(self.caso(falha=REDE, respostas=0)[0], sit.EM_DIA)

    def test_conjunto_sem_dia_esperado(self):
        self.assertEqual(self.caso(cobre="2026-07", esperado=None)[0], sit.EM_DIA)
        self.assertEqual(self.caso(cobre="2026-07", esperado=None, falha=REDE, resta=False, respostas=0)[0], sit.FORA_DO_AR)

    def test_ha_tentativa_na_janela(self):
        self.assertTrue(sit.ha_tentativa(br(26, 15, 9)))
        self.assertFalse(sit.ha_tentativa(br(26, 16, 9)), "16h07 é a última da janela das 13h07")
        self.assertTrue(sit.ha_tentativa(br(26, 23, 39)), "falta a de 0h37")
        self.assertFalse(sit.ha_tentativa(br(27, 0, 39)))


class Registrar(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name)
        for c in f.CONJUNTOS:
            self.cobrir(c.id, estado.esperado(c.id, date(2026, 12, 26), "13h"))
        self.gravar("estado/ccee.json", {"arquivos": {}, "cobre_ate": "2026-12-26"})
        self.gravar("estado/distribuicao.json", {"continuidade_ate": "2026-07", "gd_referencia": "2026-12"})
        self.bruto()

    def gravar(self, nome, conteudo):
        destino = self.raiz / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(conteudo), encoding="utf-8")

    def cobrir(self, conjunto, dia):
        self.gravar(f"manifesto/ons/{conjunto}.json", {"arquivos": {"a": {"cobre_ate": dia.isoformat()}}})

    def bruto(self, falhas_ons=(), ccee=None, portal=None):
        self.gravar(".bruto/resumo.json", {"conjuntos": [c.id for c in f.CONJUNTOS], "falhas": list(falhas_ons)})
        self.gravar(".bruto/ccee.json", {"mudou": False} | ({"erro": ccee} if ccee else {}))
        self.gravar(".bruto/aneel.json", {"conjuntos": {c: portal or {"ok": True} for c in (distribuicao.CONTINUIDADE, distribuicao.GD)}})

    def registrar(self, agora, **kw):
        registro = sit.registrar(self.raiz, agora, **kw)
        self.assertEqual(registro, json.loads((self.raiz / "estado/fontes.json").read_text(encoding="utf-8")))
        return {c["conjunto"]: c for c in registro["conjuntos"]}

    def test_uma_entrada_por_conjunto(self):
        visto = self.registrar(br(26, 13, 9))
        self.assertEqual(len(visto), 8 + 1 + 2)
        self.assertEqual({c["situacao"] for c in visto.values()}, {sit.EM_DIA})
        self.assertEqual(visto[f.CMO.id]["proxima_tentativa"], "2026-12-26T14:07:00-03:00")
        self.assertEqual((visto[sit.PLD]["esperado_ate"], visto[distribuicao.GD]["esperado_ate"]), ("2026-12-26", None))

    def test_aneel_fora_do_ar_nao_atrasa_as_outras(self):
        self.bruto(portal={"ok": False, "erro": "URLError: sem resposta"})
        for hora in (13, 14, 15, 16):
            visto = self.registrar(br(26, hora, 9))
        self.assertEqual({c["situacao"] for c in visto.values() if c["fonte"] != "ANEEL"}, {sit.EM_DIA})
        aneel = visto[distribuicao.GD]
        self.assertEqual((aneel["situacao"], aneel["tentativas"], aneel["respostas"]), (sit.FORA_DO_AR, 4, 0))
        self.assertIn("sem resposta", aneel["motivo"])

    def test_pagina_da_ccee_sem_arquivos_e_falha_nossa(self):
        self.bruto(ccee={"tipo": falhas.ESQUEMA, "mensagem": "nenhum arquivo pld_horario de 2026"})
        visto = self.registrar(br(26, 13, 9))
        self.assertEqual(visto[sit.PLD]["situacao"], sit.FALHA_NOSSA)
        self.assertEqual(visto[f.CMO.id]["situacao"], sit.EM_DIA)

    def test_as_tentativas_recomecam_a_cada_janela(self):
        self.cobrir(f.CMO.id, date(2026, 12, 25))
        self.assertEqual(self.registrar(br(26, 13, 9))[f.CMO.id]["situacao"], sit.AGUARDANDO)
        ultima = self.registrar(br(26, 16, 9))[f.CMO.id]
        self.assertEqual((ultima["situacao"], ultima["tentativas"]), (sit.NAO_PUBLICOU, 2))
        self.assertEqual(self.registrar(br(26, 21, 39))[f.CMO.id]["tentativas"], 1)

    def test_o_horario_de_cada_tentativa_da_janela_fica_registrado(self):
        self.registrar(br(26, 13, 9))
        visto = self.registrar(br(26, 14, 9))[f.CMO.id]
        self.assertEqual(visto["tentativas_em"], ["2026-12-26T13:09:00-03:00", "2026-12-26T14:09:00-03:00"])
        self.assertEqual(self.registrar(br(26, 21, 39))[f.CMO.id]["tentativas_em"], ["2026-12-26T21:39:00-03:00"])

    def test_registro_anterior_sem_os_horarios_nao_quebra(self):
        self.registrar(br(26, 13, 9))
        arquivo = sit.caminho(self.raiz)
        antigo = json.loads(arquivo.read_text(encoding="utf-8"))
        for c in antigo["conjuntos"]:
            del c["tentativas_em"]
        arquivo.write_text(json.dumps(antigo), encoding="utf-8")
        visto = self.registrar(br(26, 14, 9))[f.CMO.id]
        self.assertEqual((visto["tentativas"], visto["tentativas_em"]), (2, ["2026-12-26T14:09:00-03:00"]))

    def test_o_pld_do_dia_seguinte_e_esperado_a_noite(self):
        noite = self.registrar(br(26, 21, 39))[sit.PLD]
        self.assertEqual((noite["esperado_ate"], noite["situacao"]), ("2026-12-27", sit.AGUARDANDO))

    def test_coleta_que_quebrou_e_falha_nossa(self):
        (self.raiz / ".bruto/resumo.json").unlink()
        self.assertEqual(self.registrar(br(26, 13, 9))[f.EAR.id]["situacao"], sit.FALHA_NOSSA)

    def test_coleta_de_um_so_conjunto_mantem_os_outros(self):
        self.registrar(br(26, 13, 9))
        self.gravar(".bruto/resumo.json", {"conjuntos": [f.EAR.id], "falhas": []})
        visto = self.registrar(br(26, 14, 9))
        self.assertEqual((visto[f.EAR.id]["tentativas"], visto[f.ENA.id]["tentativas"]), (2, 1))

    def test_falha_da_coleta_semanal_fica_ate_a_proxima(self):
        self.gravar(".bruto/distribuicao.json", {"mudou": False, "erro": ESQUEMA})
        self.assertEqual(self.registrar(br(28, 13, 40), somente_aneel=True)[distribuicao.GD]["situacao"], sit.FALHA_NOSSA)
        depois = self.registrar(br(28, 21, 39))[distribuicao.GD]
        self.assertEqual((depois["situacao"], depois["motivo"]), (sit.FALHA_NOSSA, "colunas ausentes"))
        self.gravar(".bruto/distribuicao.json", {"mudou": False, "originais": []})
        self.assertEqual(self.registrar(br(29, 13, 40), somente_aneel=True)[distribuicao.GD]["situacao"], sit.EM_DIA)

    def test_ultimo_dia_com_uma_fonte_a_menos_e_incompleto(self):
        linhas = []
        for dia in range(10, 26):
            for hora in range(24):
                instante = datetime(2026, 12, dia, hora)
                for fonte, mw in (("hidraulica", 40000.0), ("termica", 8000.0), ("nuclear", 1700.0)):
                    if not (fonte == "nuclear" and dia == 25):
                        linhas.append({"instante": instante, "subsistema": "SE", "fonte": fonte, "geracao_mwmed": mw})
        saida.gravar(self.raiz, s.GERACAO_HORARIA, 2026, linhas)
        geracao = self.registrar(br(26, 13, 9))[f.GERACAO.id]
        self.assertEqual((geracao["situacao"], geracao["motivo"]), (sit.INCOMPLETO, "geração nuclear sem dados"))
        self.assertEqual((geracao["cobre_ate"], geracao["ultimo_completo"]), ("2026-12-25", "2026-12-24"))


if __name__ == "__main__":
    unittest.main()
