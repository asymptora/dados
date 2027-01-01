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
#: A soma é a da geração: o dia normal fecha.
CARGA = {"SE": 33000.0, "S": 14000.0, "NE": 14000.0, "N": 9000.0}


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
    """As suspeitas de falta e de nível; o balanço tem classe própria."""
    return [(s.dia, s.grandeza, s.motivo) for s in conferencia.suspeitas(conferencia.Linhas(*_dados(**kw))) if s.motivo != "balanco"]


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


class Balanco(unittest.TestCase):
    """A carga contra a soma da geração do SIN, hora a hora."""

    def balanco(self, **kw):
        return [s for s in conferencia.suspeitas(conferencia.Linhas(*_dados(**kw))) if s.motivo == "balanco"]

    def test_carga_baixa_demais_para_a_regra_de_nivel(self):
        # Como em 25/12/2026: a carga fica acima de 40% da mediana, e a geração, normal.
        (s,) = self.balanco(carga={"SE": 20000.0})
        self.assertEqual((s.dia, s.grandeza, s.horas, s.valor, s.mediana_vizinhos), (ALVO, "carga e geracao", 24, 13000.0, None))
        self.assertEqual(_suspeitas(carga={"SE": 20000.0}), [], "as outras regras não veem o dia")
        self.assertEqual(conferencia.descricao(s.como_dict()), "carga e geracao com diferença de até 13000 MWmed em 24 h")

    def test_natal_de_2026(self):
        """25/12/2026 no SIN, hora a hora: na coleta de 28/12, às 13h, a do fechamento, e com a carga corrigida."""
        errada = [80111, 80504, 79892, 78542, 77028, 72564, 64716, 55620, 46793, 40099, 36358, 35624, 35896, 37151, 41608, 49746, 60156, 70527, 79443, 85297, 87709, 89061, 89441, 87637]
        geracao_de_28 = [86834, 87174, 86501, 85093, 83543, 80633, 79842, 80463, 80651, 81603, 83139, 84810, 84435, 81967, 80223, 80598, 82299, 84331, 87117, 92257, 94693, 96018, 96290, 94441]
        certa = [87036, 87405, 86767, 85394, 83816, 80919, 79823, 80550, 80661, 81600, 83204, 84927, 84565, 82144, 80438, 80797, 82577, 84615, 87295, 92401, 94845, 96172, 96472, 94662]
        geracao_atual = [86815, 87186, 86532, 85155, 83595, 80760, 79861, 80541, 80621, 81586, 83200, 84926, 84565, 82139, 80417, 80748, 82490, 84586, 87244, 92319, 94755, 96064, 96329, 94490]

        def maior(carga, geracao):
            horas = _horas(date(2026, 12, 25))
            c = [{"instante": h, "subsistema": "SE", "carga_mwmed": float(v)} for h, v in zip(horas, carga)]
            g = [{"instante": h, "subsistema": "SE", "fonte": "hidraulica", "geracao_mwmed": float(v)} for h, v in zip(horas, geracao)]
            return [round(s.valor, -2) for s in conferencia.suspeitas(conferencia.Linhas(c, g))]

        self.assertEqual(maior(errada, geracao_de_28), [49200.0])
        self.assertEqual(maior(certa, geracao_atual), [])

    def test_limite(self):
        self.assertEqual(self.balanco(carga={"SE": 33000.0 - conferencia.LIMITE_BALANCO}), [])
        self.assertEqual(len(self.balanco(carga={"SE": 33000.0 - conferencia.LIMITE_BALANCO - 1})), 1)
        self.assertEqual(len(self.balanco(carga={"SE": 33000.0 + conferencia.LIMITE_BALANCO + 1})), 1, "vale para os dois lados")

    def test_dia_ja_marcado_por_ausencia_nao_ganha_a_segunda_marca(self):
        self.assertEqual(self.balanco(geracao={"hidraulica": None}), [])
        self.assertEqual(self.balanco(geracao={"hidraulica": None}, horas=23), [])

    def test_antes_de_a_carga_incluir_a_mmgd_nao_vale(self):
        c, g, m = _dados(carga={"SE": 20000.0})
        recuo = ALVO - (conferencia.INICIO_BALANCO - timedelta(days=1))
        for l in c + g:
            l["instante"] -= recuo
        self.assertEqual([s for s in conferencia.suspeitas(conferencia.Linhas(c, g)) if s.motivo == "balanco"], [])
        for l in c + g:
            l["instante"] += timedelta(days=1)
        self.assertEqual([s.dia for s in conferencia.suspeitas(conferencia.Linhas(c, g)) if s.motivo == "balanco"], [conferencia.INICIO_BALANCO])

    def test_historico_gravado_nao_tem_dia_marcado_so_por_esta_regra(self):
        raiz = Path(__file__).resolve().parents[1]
        # Só o que não muda: o dia mais novo pode estar errado na fonte.
        todas = conferencia.suspeitas(conferencia.ler_linhas(raiz, range(2023, 2027)), ate=date(2026, 12, 29))
        outras = {s.dia for s in todas if s.motivo != "balanco" and s.grandeza.startswith(("carga", "geracao"))}
        self.assertEqual([s for s in todas if s.motivo == "balanco" and s.dia not in outras], [])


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
