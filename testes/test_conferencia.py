"""Conferência: a regra de completude com dados sintéticos, sem rede e sem as séries gravadas."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from coletor import conferencia, saida
from coletor.__main__ import main
from coletor.series import CARGA_HORARIA, CMO_HORARIO, GERACAO_HORARIA

BRT = timezone(timedelta(hours=-3))
INICIO = date(2026, 12, 1)
DIAS = 15
ALVO = date(2026, 12, 8)  # o dia do meio: 7 vizinhos de cada lado
SUBS = ("SE", "S", "NE", "N")
NORMAL = {"hidraulica": 40000.0, "termica": 8000.0, "nuclear": 2000.0, "eolica": 9000.0, "solar": 6000.0, "mmgd": 5000.0}
CARGA = {"SE": 50000.0, "S": 16000.0, "NE": 17000.0, "N": 10000.0}


def _horas(dia: date, n: int = 24):
    return [datetime(dia.year, dia.month, dia.day, h, tzinfo=BRT) for h in range(n)]


def _dados(geracao=None, carga=None, horas=None, sem_cmo=()):
    """Quinze dias normais; os argumentos mudam o dia ALVO.

    geracao: {fonte: valor ou None (sem linhas)}; carga: {subsistema: valor};
    horas: quantas horas o dia ALVO tem; sem_cmo: dias sem nenhuma linha de CMO.
    """
    g, c, m = [], [], []
    for k in range(DIAS):
        dia = INICIO + timedelta(days=k)
        alvo = dia == ALVO
        for instante in _horas(dia, horas if alvo and horas else 24):
            for fonte, valor in NORMAL.items():
                if alvo and geracao and fonte in geracao:
                    valor = geracao[fonte]
                if valor is not None:
                    g.append({"instante": instante, "subsistema": "SE", "fonte": fonte, "geracao_mwmed": valor})
            for s in SUBS:
                valor = carga[s] if alvo and carga and s in carga else CARGA[s]
                c.append({"instante": instante, "subsistema": s, "carga_mwmed": valor})
                if dia not in sem_cmo:
                    m.append({"instante": instante, "subsistema": s, "cmo_rs_mwh": 100.0, "meias_horas": 2})
    return c, g, m


def _suspeitas(**kw):
    return [(s.dia, s.grandeza, s.motivo) for s in conferencia.suspeitas(conferencia.Linhas(*_dados(**kw)))]


class Completude(unittest.TestCase):
    def test_dia_completo_nao_e_suspeito(self):
        self.assertEqual(_suspeitas(), [])

    def test_fonte_ausente_e_suspeita(self):
        self.assertEqual(_suspeitas(geracao={"termica": None}), [(ALVO, "geracao termica", "ausente")])

    def test_eolica_e_solar_ausentes_tambem_sao_suspeitas(self):
        self.assertEqual(
            _suspeitas(geracao={"eolica": None, "solar": None}),
            [(ALVO, "geracao eolica", "ausente"), (ALVO, "geracao solar", "ausente")],
        )

    def test_queda_abrupta_e_suspeita(self):
        self.assertEqual(_suspeitas(geracao={"termica": 0.3 * NORMAL["termica"]}), [(ALVO, "geracao termica", "nivel")])
        self.assertEqual(_suspeitas(geracao={"hidraulica": 0.3 * NORMAL["hidraulica"]}), [(ALVO, "geracao hidraulica", "nivel")])
        self.assertEqual(_suspeitas(carga={"N": 0.3 * CARGA["N"]}), [(ALVO, "carga N", "nivel")])

    def test_queda_acima_do_limiar_nao_e_suspeita(self):
        self.assertEqual(_suspeitas(geracao={"termica": 0.45 * NORMAL["termica"]}, carga={"N": 0.69 * CARGA["N"]}), [])

    def test_eolica_e_solar_fracas_nao_sao_suspeitas(self):
        self.assertEqual(_suspeitas(geracao={"eolica": 0.05 * NORMAL["eolica"], "solar": 0.05 * NORMAL["solar"]}), [])

    def test_nuclear_ausente_com_vizinhos_presentes_e_suspeita(self):
        self.assertEqual(_suspeitas(geracao={"nuclear": None}), [(ALVO, "geracao nuclear", "ausente")])

    def test_nuclear_com_valor_zero_e_parada_real(self):
        self.assertEqual(_suspeitas(geracao={"nuclear": 0.0}), [])

    def test_mmgd_tem_limiar_proprio(self):
        self.assertEqual(_suspeitas(geracao={"mmgd": 67.0}), [(ALVO, "geracao mmgd", "nivel")])
        self.assertEqual(_suspeitas(geracao={"mmgd": 0.5 * NORMAL["mmgd"]}), [])

    def test_hora_faltante_e_suspeita(self):
        s = _suspeitas(horas=23)
        self.assertEqual({m for _, _, m in s}, {"horas"})
        self.assertEqual(len(s), len(NORMAL) + 2 * len(SUBS), "toda grandeza do dia tem 23 h")

    def test_cmo_ausente_e_suspeito_e_o_texto_agrupa_os_subsistemas(self):
        lista = conferencia.suspeitas(conferencia.Linhas(*_dados(sem_cmo=(ALVO,))))
        self.assertEqual([(s.grandeza, s.motivo) for s in lista], [(f"cmo {s}", "ausente") for s in ("N", "NE", "S", "SE")])
        rel = {"desde": None, "suspeitas": [s.como_dict() for s in lista]}
        self.assertIn(f"{ALVO.isoformat()}  cmo sem linhas", conferencia.texto(rel))

    def test_sem_vizinhos_nao_ha_juizo(self):
        """Uma fonte que começa no meio da série (a MMGD em 29/04/2023) não é ausente antes de existir."""
        c, g, m = _dados()
        g = [l for l in g if not (l["fonte"] == "mmgd" and l["instante"].date() < ALVO)]
        self.assertEqual(conferencia.suspeitas(conferencia.Linhas(c, g, m)), [])

    def test_ultimo_dia_e_julgado_pelos_dias_anteriores(self):
        c, g, m = _dados()
        ultimo = INICIO + timedelta(days=DIAS - 1)
        g = [l for l in g if not (l["fonte"] == "termica" and l["instante"].date() == ultimo)]
        self.assertEqual([(s.dia, s.grandeza) for s in conferencia.suspeitas(conferencia.Linhas(c, g, m))], [(ultimo, "geracao termica")])

    def test_desde_corta_o_inicio(self):
        self.assertEqual(conferencia.suspeitas(conferencia.Linhas(*_dados(geracao={"termica": None})), desde=ALVO + timedelta(days=1)), [])


class Comando(unittest.TestCase):
    def _raiz(self, tmp: Path, **kw) -> Path:
        carga, geracao, cmo = _dados(**kw)
        for serie, linhas in ((CARGA_HORARIA, carga), (GERACAO_HORARIA, geracao), (CMO_HORARIO, cmo)):
            saida.gravar(tmp, serie, 2026, linhas)
        return tmp

    def test_le_as_series_gravadas_e_sai_com_zero(self):
        with tempfile.TemporaryDirectory() as d:
            raiz = self._raiz(Path(d) / "repo", geracao={"nuclear": None})
            destino = Path(d) / "relatorio.json"
            out = io.StringIO()
            with redirect_stdout(out):
                codigo = main(["conferencia", "--raiz", str(raiz), "--json", str(destino)])
            self.assertEqual(codigo, 0)
            self.assertIn(f"{ALVO.isoformat()}  geracao nuclear sem linhas", out.getvalue())
            rel = json.loads(destino.read_text(encoding="utf-8"))
            self.assertEqual([(s["dia"], s["grandeza"]) for s in rel["suspeitas"]], [(ALVO.isoformat(), "geracao nuclear")])

    def test_nao_grava_dentro_do_repositorio(self):
        with tempfile.TemporaryDirectory() as d:
            raiz = self._raiz(Path(d))
            destino = raiz / "relatorio.json"
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
                codigo = main(["conferencia", "--raiz", str(raiz), "--json", str(destino)])
            self.assertEqual(codigo, 0)
            self.assertFalse(destino.exists())
            self.assertIn("dentro do repositório", err.getvalue())


if __name__ == "__main__":
    unittest.main()
