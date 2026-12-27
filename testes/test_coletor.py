"""Testes dos coletores com dados de exemplo em memória (sem rede)."""

from __future__ import annotations

import contextlib
import io
import hashlib
import json
import re
import tempfile
import unittest
from datetime import timedelta, date, datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from coletor import agregacao as ag
from coletor import baixar, estado, parquet, saida
from coletor import fontes as f
from coletor import series as s
from coletor.__main__ import main
from coletor.coleta import coletar
from coletor.esquema import ErroDeEsquema, validar


def _parquet(tabela: pa.Table) -> bytes:
    destino = io.BytesIO()
    pq.write_table(tabela, destino)
    return destino.getvalue()


def _tabela_cmo(dia: str = "2026-12-19", valor: str = "100.0") -> pa.Table:
    instantes, subs, valores = [], [], []
    for sub in f.SUBSISTEMAS:
        for hora in range(24):
            for minuto in (0, 30):
                instantes.append(datetime.fromisoformat(f"{dia} {hora:02d}:{minuto:02d}:00"))
                subs.append(sub + (" " if sub == "S" else ""))  # o ONS às vezes deixa espaço
                valores.append(valor)
    return pa.table(
        {
            "id_subsistema": subs,
            "nom_subsistema": ["x"] * len(subs),
            "din_instante": pa.array(instantes, pa.timestamp("ns")),
            "val_cmo": valores,
        }
    )


class Esquema(unittest.TestCase):
    def test_tabela_valida_passa_e_limpa_codigos(self):
        linhas = validar(f.CMO, _tabela_cmo(), "teste")
        self.assertEqual(len(linhas), 4 * 48)
        self.assertEqual({l["id_subsistema"] for l in linhas}, set(f.SUBSISTEMAS))
        self.assertEqual(linhas[0]["val_cmo"], 100.0)

    def test_coluna_ausente(self):
        with self.assertRaisesRegex(ErroDeEsquema, "colunas ausentes"):
            validar(f.CMO, _tabela_cmo().drop_columns(["val_cmo"]), "teste")

    def test_tipo_inesperado(self):
        tabela = _tabela_cmo().set_column(2, "din_instante", pa.array([1] * (4 * 48), pa.int64()))
        with self.assertRaisesRegex(ErroDeEsquema, "tem tipo"):
            validar(f.CMO, tabela, "teste")

    def test_codigo_desconhecido(self):
        tabela = _tabela_cmo().set_column(0, "id_subsistema", pa.array(["XX"] * (4 * 48)))
        with self.assertRaisesRegex(ErroDeEsquema, "código desconhecido"):
            validar(f.CMO, tabela, "teste")

    def test_valor_ilegivel(self):
        with self.assertRaisesRegex(ErroDeEsquema, "val_cmo"):
            validar(f.CMO, _tabela_cmo(valor="abc"), "teste")

    def test_linha_repetida(self):
        tabela = pa.concat_tables([_tabela_cmo(), _tabela_cmo().slice(0, 1)])
        with self.assertRaisesRegex(ErroDeEsquema, "linha 192 repetida"):
            validar(f.CMO, tabela, "teste")

    def test_valor_infinito_ou_nan(self):
        for valor in ("nan", "inf"):
            with self.assertRaisesRegex(ErroDeEsquema, "não é um número finito"):
                validar(f.CMO, _tabela_cmo(valor=valor), "teste")

    def test_data_fora_do_periodo_do_arquivo(self):
        validar(f.CMO, _tabela_cmo(), "teste", date(2026, 12, 1), date(2027, 1, 1))
        with self.assertRaisesRegex(ErroDeEsquema, "2026-12-19, fora do período"):
            validar(f.CMO, _tabela_cmo(), "teste", date(2026, 11, 1), date(2026, 12, 1))

    def _intercambio(self, com_programado: bool) -> pa.Table:
        colunas = {
            "din_instante": pa.array([datetime(2025, 6, 1, 0, 0)]),
            "id_subsistema_origem": pa.array(["N"]),
            "id_subsistema_destino": pa.array(["NE"]),
            "val_intercambiomwmed": pa.array(["1234.5"]),
        }
        if com_programado:
            colunas["val_intercambioprogmwmed"] = pa.array(["1200.0"])
        return pa.table(colunas)

    def test_coluna_opcional_em_arquivo_antigo_fica_vazia(self):
        linhas = validar(f.INTERCAMBIO, self._intercambio(False), "teste", date(2025, 1, 1))
        self.assertIsNone(linhas[0]["val_intercambioprogmwmed"])
        self.assertEqual(linhas[0]["val_intercambiomwmed"], 1234.5)

    def test_coluna_opcional_falta_em_arquivo_novo(self):
        with self.assertRaisesRegex(ErroDeEsquema, "colunas ausentes"):
            validar(f.INTERCAMBIO, self._intercambio(False), "teste", date(2026, 1, 1))

    def test_coluna_opcional_presente_e_lida(self):
        linhas = validar(f.INTERCAMBIO, self._intercambio(True), "teste", date(2025, 1, 1))
        self.assertEqual(linhas[0]["val_intercambioprogmwmed"], 1200.0)

    def test_virgula_decimal(self):
        linhas = validar(f.CMO, _tabela_cmo(valor="12,5"), "teste")
        self.assertEqual(linhas[0]["val_cmo"], 12.5)


class Agregacao(unittest.TestCase):
    def test_cmo_horario_media_das_meias_horas(self):
        linhas = [
            {"din_instante": datetime(2026, 1, 1, 10, 0), "id_subsistema": "SE", "val_cmo": 100.0},
            {"din_instante": datetime(2026, 1, 1, 10, 30), "id_subsistema": "SE", "val_cmo": 200.0},
            {"din_instante": datetime(2026, 1, 1, 11, 0), "id_subsistema": "SE", "val_cmo": 50.0},
        ]
        horas = {l["instante"].hour: l for l in ag.cmo_horario(linhas)}
        self.assertEqual(horas[10]["cmo_rs_mwh"], 150.0)
        self.assertEqual(horas[10]["meias_horas"], 2)
        self.assertEqual(horas[11]["meias_horas"], 1)

    def test_fonte_da_usina(self):
        base = {"cod_modalidadeoperacao": "TIPO I", "nom_tipousina": "FOTOVOLTAICA"}
        self.assertEqual(ag.fonte_da_usina(base), "solar")
        self.assertEqual(ag.fonte_da_usina({**base, "cod_modalidadeoperacao": "Pequenas Usinas (MMGD)"}), "mmgd")
        self.assertEqual(ag.fonte_da_usina({**base, "nom_tipousina": "EOLIELÉTRICA"}), "eolica")

    def test_cortes_meia_hora_vira_mwh_e_ignora_sem_razao(self):
        base = {
            "id_subsistema": "NE", "id_estado": "BA", "nom_usina": "U", "id_ons": "X", "ceg": "-",
            "cod_origemrestricao": "SIS", "num_minutos_restricao": 30,
        }
        linhas = [
            {**base, "din_instante": datetime(2026, 1, 1, 10, 0), "cod_razaorestricao": "ENE", "val_geracaonaorealizadaapurada": 40.0, "val_geracaonaorealizadaapuradafinal": 30.0},
            {**base, "din_instante": datetime(2026, 1, 1, 10, 30), "cod_razaorestricao": "ENE", "val_geracaonaorealizadaapurada": 20.0, "val_geracaonaorealizadaapuradafinal": 0.0},
            {**base, "din_instante": datetime(2026, 1, 1, 11, 0), "cod_razaorestricao": "", "val_geracaonaorealizadaapurada": 99.0, "val_geracaonaorealizadaapuradafinal": 99.0},
        ]
        diario = ag.cortes_usina_diario(linhas, "eolica")
        self.assertEqual(len(diario), 1)
        self.assertEqual(diario[0]["energia_nao_gerada_mwh"], 30.0)
        self.assertEqual(diario[0]["energia_nao_gerada_final_mwh"], 15.0)
        self.assertEqual(diario[0]["minutos_restricao"], 60)
        horario = ag.cortes_horario(linhas, "eolica")
        self.assertEqual([(l["instante"].hour, l["energia_nao_gerada_mwh"], l["energia_nao_gerada_final_mwh"]) for l in horario], [(10, 30.0, 15.0)])

    def _meias_horas(self, *valores):
        """Uma usina, das 10h em diante: (GNRa, GNRaf, geração) em cada meia hora com corte."""
        base = {"id_subsistema": "NE", "id_estado": "BA", "nom_usina": "U", "id_ons": "X", "ceg": "-", "cod_origemrestricao": "SIS", "num_minutos_restricao": 30, "cod_razaorestricao": "ENE"}
        return [
            {**base, "din_instante": datetime(2026, 1, 1, 10 + k // 2, 30 * (k % 2)), "val_geracaonaorealizadaapurada": a, "val_geracaonaorealizadaapuradafinal": b, "val_geracao": g}
            for k, (a, b, g) in enumerate(valores)
        ]

    def test_energia_final_que_nao_veio_so_e_zero_se_a_inicial_e_zero(self):
        # 10h: a final que falta é zero, porque nunca passa da inicial. 11h: não dá para saber.
        linhas = self._meias_horas((0.0, None, 1.0), (8.0, 6.0, 1.0), (8.0, None, 1.0), (8.0, 6.0, 1.0))
        horario = ag.cortes_horario(linhas, "solar")
        self.assertEqual([(l["energia_nao_gerada_mwh"], l["energia_nao_gerada_final_mwh"]) for l in horario], [(4.0, 3.0), (8.0, None)])
        self.assertIsNone(ag.cortes_usina_diario(linhas, "solar")[0]["energia_nao_gerada_final_mwh"])

    def test_regra_atual_ate_julho_de_2025(self):
        def energia(geracao, limite, disponibilidade, referencia, quando=datetime(2025, 7, 31, 23, 30)):
            linha = {**self._meias_horas((99.0, 0.0, geracao))[0], "din_instante": quando, "val_geracaolimitada": limite, "val_disponibilidade": disponibilidade, "val_geracaoreferencia": referencia}
            (diario,), (horario,) = ag.cortes_usina_diario([linha], "eolica"), ag.cortes_horario([linha], "eolica")
            self.assertEqual(diario["energia_nao_gerada_regra_atual_mwh"], horario["energia_nao_gerada_regra_atual_mwh"])
            return horario["energia_nao_gerada_regra_atual_mwh"]

        # Gerou o limite: vale a referência inteira. (200 - 100) × 0,5 h.
        self.assertEqual(energia(100.0, 100.0, 500.0, 200.0), 50.0)
        # A disponibilidade é o teto da referência.
        self.assertEqual(energia(100.0, 100.0, 150.0, 200.0), 25.0)
        # 10 MW abaixo do limite: só os 10 saem.
        self.assertEqual(energia(90.0, 100.0, 500.0, 200.0), 50.0)
        # Na tolerância exata, nada sai: 5 MW em 100, e 1 MW em 20 (5% é menor que 5 MW).
        self.assertEqual(energia(95.0, 100.0, 500.0, 200.0), 52.5)
        self.assertEqual(energia(19.0, 20.0, 500.0, 40.0), 10.5)
        self.assertEqual(energia(18.0, 20.0, 500.0, 40.0), 10.0)
        # Igual à tolerância, que em binário passaria dela: 0,6 menos 0,57 dá 0,03000000000000003.
        self.assertGreater(0.6 - 0.57, 0.05 * 0.6)
        self.assertEqual(energia(0.57, 0.6, 500.0, 10.57), 5.0)
        # Num limite de 400, valem os 5 MW, e não os 20 de 5%.
        self.assertEqual(energia(390.0, 400.0, 900.0, 500.0), 50.0)
        # Resultado negativo vale zero; valor que falta não vira zero.
        self.assertEqual(energia(50.0, 100.0, 500.0, 80.0), 0.0)
        self.assertIsNone(energia(90.0, 100.0, None, 200.0))

    def test_regra_atual_desde_agosto_de_2025_e_a_do_ons(self):
        (linha,) = self._meias_horas((99.0, 7.0, 100.0))
        linha.update(din_instante=datetime(2025, 8, 1), val_geracaolimitada=100.0, val_disponibilidade=0.0, val_geracaoreferencia=200.0)
        self.assertEqual(ag.cortes_horario([linha], "solar")[0]["energia_nao_gerada_regra_atual_mwh"], 3.5)

    def test_regra_atual_vale_tambem_em_setembro_de_2026(self):
        # O ONS publicou 7 MW, sem o teto da disponibilidade; com o teto, sobram 2 MW.
        (linha,) = self._meias_horas((99.0, 7.0, 100.0))
        linha.update(val_geracaolimitada=100.0, val_disponibilidade=102.0, val_geracaoreferencia=107.0)
        for quando, esperado in {
            datetime(2026, 8, 31, 23, 30): 3.5,
            datetime(2026, 9, 1, 0, 0): 1.0,
            datetime(2026, 9, 30, 23, 30): 1.0,
            datetime(2026, 10, 1, 0, 0): 3.5,
            datetime(2025, 9, 15, 12, 0): 3.5,
        }.items():
            with self.subTest(quando):
                horario = ag.cortes_horario([linha | {"din_instante": quando}], "solar")[0]
                self.assertEqual((horario["energia_nao_gerada_regra_atual_mwh"], horario["energia_nao_gerada_final_mwh"]), (esperado, 3.5))

    def test_geracao_apurada_conta_as_horas_sem_corte(self):
        linhas = self._meias_horas((0.0, 0.0, 10.0), (0.0, 0.0, 30.0), (5.0, 5.0, 4.0), (5.0, 5.0, None))
        linhas[0]["cod_razaorestricao"] = linhas[1]["cod_razaorestricao"] = ""
        self.assertEqual([(l["instante"].hour, l["fonte"], l["geracao_verificada_mwh"]) for l in ag.geracao_apurada_horaria(linhas, "solar")], [(10, "solar", 20.0), (11, "solar", None)])

    def test_carga_liquida_sin_e_rampa(self):
        carga, geracao = [], []
        for hora, valor in ((10, 100.0), (11, 130.0)):
            instante = datetime(2026, 1, 1, hora)
            for sub in f.SUBSISTEMAS:
                carga.append({"instante": instante, "subsistema": sub, "carga_mwmed": valor})
                geracao.append({"instante": instante, "subsistema": sub, "fonte": "eolica", "geracao_mwmed": 10.0})
                geracao.append({"instante": instante, "subsistema": sub, "fonte": "mmgd", "geracao_mwmed": 5.0})
                geracao.append({"instante": instante, "subsistema": sub, "fonte": "hidraulica", "geracao_mwmed": 50.0})
        linhas = {(l["instante"].hour, l["subsistema"]): l for l in ag.carga_liquida(carga, geracao)}
        self.assertEqual(linhas[(10, "SE")]["carga_liquida_mwmed"], 85.0)
        self.assertIsNone(linhas[(10, "SE")]["rampa_mw_h"])
        self.assertEqual(linhas[(11, "SE")]["rampa_mw_h"], 30.0)
        self.assertEqual(linhas[(11, "SIN")]["carga_liquida_mwmed"], 4 * 115.0)
        self.assertEqual(linhas[(11, "SIN")]["rampa_mw_h"], 120.0)

    def test_carga_liquida_so_a_partir_de_29_04_2023(self):
        instante = datetime(2023, 4, 28, 12)
        carga = [{"instante": instante, "subsistema": "SE", "carga_mwmed": 1.0}]
        geracao = [{"instante": instante, "subsistema": "SE", "fonte": "eolica", "geracao_mwmed": 1.0}]
        self.assertEqual(ag.carga_liquida(carga, geracao), [])


class Saida(unittest.TestCase):
    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp())

    def _linhas(self, mes: int, valor: float):
        return [{"data": date(2026, mes, d), "subsistema": "SE", "ear_max_mwmes": 1.0, "ear_mwmes": valor, "ear_percentual": 50.0} for d in (1, 2)]

    def test_licenca_e_atribuicao_dentro_dos_arquivos(self):
        saida.gravar(self.raiz, s.EAR_DIARIO, 2026, self._linhas(1, 1.0))
        texto = (self.raiz / "series/ons/ear-diario/2026/2026-01.csv").read_text(encoding="utf-8")
        self.assertIn("# Licença: Creative Commons Atribuição", texto)
        self.assertIn("# Atribuição: Fonte: ONS", texto)
        self.assertIn("Valores sujeitos a revisão pela fonte", texto)

    def test_um_arquivo_por_mes_e_so_o_que_mudou_e_regravado(self):
        saida.gravar(self.raiz, s.EAR_DIARIO, 2026, self._linhas(1, 1.0) + self._linhas(2, 1.0))
        gravados = saida.gravar(self.raiz, s.EAR_DIARIO, 2026, self._linhas(1, 1.0) + self._linhas(2, 9.0))
        self.assertEqual([p.relative_to(self.raiz).as_posix() for p in gravados], ["series/ons/ear-diario/2026/2026-02.csv"])
        self.assertEqual([l["ear_mwmes"] for l in saida.ler(self.raiz, s.EAR_DIARIO, 2026)], [1.0, 1.0, 9.0, 9.0])

    def test_mes_que_fica_sem_linhas_continua_com_o_cabecalho(self):
        saida.gravar(self.raiz, s.EAR_DIARIO, 2026, self._linhas(1, 1.0) + self._linhas(2, 1.0))
        saida.gravar(self.raiz, s.EAR_DIARIO, 2026, self._linhas(2, 1.0))
        self.assertEqual({l["data"].month for l in saida.ler(self.raiz, s.EAR_DIARIO, 2026)}, {2})
        self.assertEqual(len(saida.arquivos(self.raiz / s.EAR_DIARIO.pasta, 2026)), 2)

    def test_parquet_do_ano_com_as_linhas_dos_meses_e_a_licenca(self):
        saida.gravar(self.raiz, s.EAR_DIARIO, 2026, self._linhas(2, 9.0) + self._linhas(1, 1.0))
        (arquivo,) = parquet.gerar(self.raiz, self.raiz / "fora")
        self.assertEqual(arquivo.name, "ear-diario-2026.parquet")
        tabela = pq.read_table(arquivo)
        self.assertEqual(tabela["ear_mwmes"].to_pylist(), [1.0, 1.0, 9.0, 9.0])
        self.assertIn("ONS", tabela.schema.metadata[b"atribuicao"].decode("utf-8"))
        antes = arquivo.read_bytes()
        parquet.gerar(self.raiz, self.raiz / "fora")
        self.assertEqual(arquivo.read_bytes(), antes, "sem dado novo, o mesmo arquivo: nada a enviar")

    def test_nao_regrava_sem_mudanca(self):
        self.assertTrue(saida.gravar(self.raiz, s.EAR_DIARIO, 2026, self._linhas(1, 1.0)))
        self.assertEqual(saida.gravar(self.raiz, s.EAR_DIARIO, 2026, self._linhas(1, 1.0)), [])

    def test_substitui_so_o_periodo(self):
        saida.gravar(self.raiz, s.EAR_DIARIO, 2026, self._linhas(1, 1.0) + self._linhas(2, 1.0))
        saida.substituir_periodo(self.raiz, s.EAR_DIARIO, datetime(2026, 2, 1), datetime(2026, 3, 1), self._linhas(2, 9.0))
        valores = {(l["data"].month, l["ear_mwmes"]) for l in saida.ler(self.raiz, s.EAR_DIARIO, 2026)}
        self.assertEqual(valores, {(1, 1.0), (2, 9.0)})

    def test_escopo_preserva_a_outra_fonte(self):
        def linha(fonte, valor):
            return {"instante": datetime(2026, 1, 1, 10), "subsistema": "NE", "fonte": fonte, "razao": "ENE", "energia_nao_gerada_mwh": valor}
        saida.gravar(self.raiz, s.CORTES_HORARIO, 2026, [linha("eolica", 1.0), linha("solar", 2.0)])
        saida.substituir_periodo(
            self.raiz, s.CORTES_HORARIO, datetime(2026, 1, 1), datetime(2026, 2, 1), [linha("eolica", 5.0)], {"fonte": "eolica"}
        )
        valores = {(l["fonte"], l["energia_nao_gerada_mwh"]) for l in saida.ler(self.raiz, s.CORTES_HORARIO, 2026)}
        self.assertEqual(valores, {("eolica", 5.0), ("solar", 2.0)})


class Estado(unittest.TestCase):
    def test_janelas(self):
        utc = timezone.utc
        self.assertEqual(estado.janela(datetime(2026, 12, 19, 16, 5, tzinfo=utc)), (date(2026, 12, 19), "13h"))
        self.assertEqual(estado.janela(datetime(2026, 12, 19, 19, 0, tzinfo=utc)), (date(2026, 12, 19), "13h"))
        self.assertEqual(estado.janela(datetime(2026, 12, 20, 0, 30, tzinfo=utc)), (date(2026, 12, 19), "21h30"))
        self.assertEqual(estado.janela(datetime(2026, 12, 20, 3, 31, tzinfo=utc)), (date(2026, 12, 19), "21h30"))
        self.assertEqual(estado.janela(datetime(2026, 12, 20, 12, 0, tzinfo=utc)), (date(2026, 12, 19), "21h30"))

    def test_tentativa_vem_do_cron(self):
        self.assertEqual(estado.tentativa("7 16 * * *"), 1)
        self.assertEqual(estado.tentativa("7 19 * * *"), 4)
        self.assertEqual(estado.tentativa("37 2 * * *"), 3)
        with self.assertRaises(ValueError):
            estado.tentativa("0 16 * * *")
        self.assertIsNone(estado.tentativa(""))
        with self.assertRaises(ValueError):
            estado.tentativa("0 20 * * *")

    def test_rotulo_da_coleta(self):
        dia = date(2026, 12, 19)
        self.assertEqual(estado.rotulo(dia, "13h", 1), "coleta 2026-12-19 13h")
        self.assertEqual(estado.rotulo(dia, "21h30", 3), "coleta 2026-12-19 21h30, tentativa 3")
        self.assertEqual(estado.rotulo(dia, "13h", None), "coleta 2026-12-19 13h, execução manual")

    def test_agendamentos_dos_workflows(self):
        # coleta e distribuicao são disparadas pelo Worker asymptora-agenda:
        # um schedule aqui rodaria cada tentativa duas vezes. verifica-publicacao,
        # o vigia do Worker, fica no agendamento do GitHub, depois dos prazos.
        pasta = Path(__file__).resolve().parent.parent / ".github" / "workflows"
        for nome in ("coleta.yml", "distribuicao.yml"):
            texto = (pasta / nome).read_text(encoding="utf-8")
            self.assertNotRegex(texto, r"(?m)^\s*schedule:", nome)
            self.assertIn("workflow_dispatch:", texto, nome)
        vigia = (pasta / "verifica-publicacao.yml").read_text(encoding="utf-8")
        self.assertRegex(vigia, r"(?m)^\s*schedule:")
        self.assertEqual(re.findall(r'- cron: "([^"]+)"', vigia), ["23 21 * * *", "53 5 * * *"])
        coleta = (pasta / "coleta.yml").read_text(encoding="utf-8")
        self.assertIn("agendamento:", coleta)
        self.assertNotIn("github.event.schedule", coleta)

    def test_agendamentos_das_janelas(self):
        # Os crons que o Worker envia: 16h07 a 19h07 e 0h37 a 3h37 UTC.
        esperados = [f"7 {h} * * *" for h in range(16, 20)] + [f"37 {h} * * *" for h in range(0, 4)]
        self.assertEqual(sorted(estado.AGENDAMENTOS), sorted(esperados))

    def test_ultimo_dia_completo(self):
        meia = [datetime(2026, 12, 19, 23, 30)]
        self.assertEqual(estado.ultimo_dia_completo(meia, 30), date(2026, 12, 19))
        self.assertEqual(estado.ultimo_dia_completo([datetime(2026, 12, 19, 22)], 60), date(2026, 12, 18))
        self.assertEqual(estado.ultimo_dia_completo([datetime(2026, 12, 18)], 1440), date(2026, 12, 18))


class Catalogo(unittest.TestCase):
    def test_periodos(self):
        self.assertEqual(baixar.periodo("X_2026_12.parquet"), (datetime(2026, 12, 1), datetime(2027, 1, 1)))
        self.assertEqual(baixar.periodo("X_2025.parquet"), (datetime(2025, 1, 1), datetime(2026, 1, 1)))
        self.assertIsNone(baixar.periodo("Dicionario.pdf"))

    def test_mensais_substituem_o_anual_do_mesmo_ano(self):
        recursos = [
            {"format": "PARQUET", "url": "https://h/d/X_2022.parquet"},
            {"format": "PARQUET", "url": "https://h/d/X_2022_01.parquet"},
            {"format": "PARQUET", "url": "https://h/d/X_2021.parquet"},
            {"format": "CSV", "url": "https://h/d/X_2023.csv"},
        ]
        self.assertEqual([a.nome for a in baixar.arquivos_do_catalogo(recursos)], ["X_2021.parquet", "X_2022_01.parquet"])

    def test_links_da_pagina_publica(self):
        # O robots.txt do portal do ONS proíbe /api/: os links vêm da página do conjunto.
        pagina = (
            '<a href="https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/x/X_2021.parquet">'
            '<a href="https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/x/X_2021.parquet">'
            '<a href="https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/x/X_2021.csv">'
        )
        recursos = baixar.links_da_pagina(pagina)
        self.assertEqual([a.nome for a in baixar.arquivos_do_catalogo(recursos)], ["X_2021.parquet"])
        self.assertNotIn("/api/", baixar.PAGINA)


class Somente(unittest.TestCase):
    """A entrada `somente` do workflow, conferida contra os conjuntos conhecidos."""

    def test_ids_conhecidos_na_ordem_da_coleta_e_sem_repeticao(self):
        self.assertEqual(f.conferir_ids([f.ENA.id, f.EAR.id, f.ENA.id]), (f.EAR.id, f.ENA.id))
        self.assertEqual(f.conferir_ids([]), ())

    def test_id_desconhecido_e_erro(self):
        with self.assertRaisesRegex(ValueError, "'ear-diario'"):
            f.conferir_ids([f.ENA.id, "ear-diario"])

    def test_linha_de_comando_recusa_sem_coletar(self):
        raiz = Path(tempfile.mkdtemp())
        with contextlib.redirect_stderr(io.StringIO()) as erro, self.assertRaises(SystemExit) as saida_:
            main(["coletar", "--raiz", str(raiz), "--somente", "ear-diario"])
        self.assertEqual(saida_.exception.code, 2)
        self.assertIn("conjunto desconhecido", erro.getvalue())
        self.assertEqual(list(raiz.iterdir()), [])


class Coleta(unittest.TestCase):
    """Coleta completa com uma fonte simulada só de CMO."""

    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp())
        self.agora = datetime(2026, 12, 19, 16, 10, tzinfo=timezone.utc)
        self.conteudo = {"https://h/CMO_SEMIHORARIO_2026.parquet": _parquet(_tabela_cmo())}

    def _coletar(self, tentativa=1):
        arquivo = baixar.ArquivoFonte("CMO_SEMIHORARIO_2026.parquet", "https://h/CMO_SEMIHORARIO_2026.parquet", datetime(2026, 1, 1), datetime(2027, 1, 1))
        return coletar(
            self.raiz, self.agora, somente=(f.CMO.id,),
            obter=lambda url: self.conteudo[url], listar=lambda c: [arquivo],
            tentativa=tentativa,
        )

    def test_ultima_tentativa_e_rotulo(self):
        self.assertTrue(self._coletar(tentativa=4).como_dict()["ultima_tentativa"])
        manual = self._coletar(tentativa=None).como_dict()
        self.assertFalse(manual["ultima_tentativa"])
        self.assertEqual(manual["rotulo"], "coleta 2026-12-19 13h, execução manual")

    def _arquivos(self):
        return sorted(p.relative_to(self.raiz).as_posix() for p in self.raiz.rglob("*") if p.is_file() and ".bruto" not in p.parts)

    def test_grava_series_manifesto_estado_e_bruto(self):
        resultado = self._coletar()
        self.assertTrue(resultado.mudou)
        self.assertIn("series/ons/cmo-horario/2026/2026-12.csv", self._arquivos())
        manif = json.loads((self.raiz / "manifesto/ons/cmo-semi-horario.json").read_text(encoding="utf-8"))
        entrada = manif["arquivos"]["CMO_SEMIHORARIO_2026.parquet"]
        anexo = (self.raiz / ".bruto" / entrada["release"] / entrada["anexo"]).read_bytes()
        self.assertEqual(hashlib.sha256(anexo).hexdigest(), entrada["sha256"], "o original é guardado byte a byte")
        self.assertEqual(entrada["cobre_ate"], "2026-12-19")
        self.assertEqual(entrada["release"], "dados-2026-12")
        situacao = json.loads((self.raiz / "estado/coleta.json").read_text(encoding="utf-8"))
        self.assertTrue(situacao["conjuntos"]["cmo-semi-horario"]["em_dia"])

    def test_sem_novidade_na_mesma_janela_nao_grava(self):
        self._coletar()
        antes = {p: (self.raiz / p).read_bytes() for p in self._arquivos()}
        self.agora = self.agora + timedelta(hours=1)
        resultado = self._coletar(tentativa=2)
        self.assertFalse(resultado.mudou)
        self.assertFalse(resultado.gravar)
        self.assertEqual(antes, {p: (self.raiz / p).read_bytes() for p in self._arquivos()})

    def test_sem_novidade_em_nova_janela_grava_so_o_estado(self):
        self._coletar()
        primeira = json.loads((self.raiz / "estado/coleta.json").read_text(encoding="utf-8"))["coleta"]
        manifesto_antes = (self.raiz / "manifesto/ons/cmo-semi-horario.json").read_bytes()
        # A janela das 21h30: a fonte não mudou.
        self.agora = datetime(2026, 12, 20, 0, 37, tzinfo=timezone.utc)
        resultado = self._coletar()
        self.assertFalse(resultado.mudou, (resultado.gravados, resultado.anexos))
        self.assertTrue(resultado.gravar)
        self.assertEqual(resultado.gravados, ["estado/coleta.json"])
        self.assertEqual(resultado.mensagem, "coleta 2026-12-19 21h30, sem novidade na fonte")
        coleta = json.loads((self.raiz / "estado/coleta.json").read_text(encoding="utf-8"))["coleta"]
        self.assertEqual(coleta["concluida_em"], primeira["concluida_em"], "a última coleta com dados novos continua a anterior")
        self.assertEqual(coleta["verificada_em"], "2026-12-19T21:37:00-03:00")
        self.assertFalse(coleta["novidade"])
        self.assertEqual((coleta["janela"], coleta["data"]), ("21h30", "2026-12-19"))
        self.assertEqual(manifesto_antes, (self.raiz / "manifesto/ons/cmo-semi-horario.json").read_bytes())

    def test_com_novidade_a_coleta_e_a_verificacao_coincidem(self):
        resultado = self._coletar()
        self.assertTrue(resultado.gravar)
        self.assertEqual(resultado.mensagem, "coleta 2026-12-19 13h")
        coleta = json.loads((self.raiz / "estado/coleta.json").read_text(encoding="utf-8"))["coleta"]
        self.assertEqual(coleta["concluida_em"], coleta["verificada_em"])
        self.assertTrue(coleta["novidade"])

    def test_esquema_errado_nao_grava_nada(self):
        self.conteudo["https://h/CMO_SEMIHORARIO_2026.parquet"] = _parquet(_tabela_cmo().drop_columns(["val_cmo"]))
        resultado = self._coletar()
        self.assertEqual([(x["conjunto"], x["tipo"]) for x in resultado.falhas], [(f.CMO.id, "esquema")])
        self.assertFalse(resultado.mudou)
        self.assertEqual(self._arquivos(), [])
        self.assertEqual(list((self.raiz / ".bruto").rglob("*.parquet")), [], "o bruto de um conjunto recusado não vai para a release")

    def test_fonte_atrasada(self):
        self.conteudo["https://h/CMO_SEMIHORARIO_2026.parquet"] = _parquet(_tabela_cmo(dia="2026-12-18"))
        self.assertIn(f.CMO.id, self._coletar().atrasados)


if __name__ == "__main__":
    unittest.main()
