"""Revisões da fonte: a coleta percebe um arquivo trocado, de qualquer ano, e registra o que mudou."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from coletor import baixar, revisoes, saida
from coletor import fontes as f
from coletor import series as s
from coletor.coleta import coletar

LISTAGEM = """<?xml version="1.0" encoding="UTF-8"?>
<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">{proximo}{itens}</ListBucketResult>"""
ITEM = "<Contents><Key>{chave}</Key><LastModified>{data}</LastModified><ETag>&quot;{etag}&quot;</ETag><Size>{tamanho}</Size></Contents>"


def _pagina(itens, proximo=""):
    return LISTAGEM.format(
        proximo=f"<NextContinuationToken>{proximo}</NextContinuationToken>" if proximo else "",
        itens="".join(ITEM.format(chave=c, data="2026-12-25T15:01:23.000Z", etag=e, tamanho=t) for c, e, t in itens),
    ).encode()


def _parquet(tabela: pa.Table) -> bytes:
    destino = io.BytesIO()
    pq.write_table(tabela, destino)
    return destino.getvalue()


def _ear(dias, valor):
    """EAR dos quatro subsistemas; valor(dia) em % de 200 MWmês."""
    linhas = [(sub, d, valor(d)) for d in dias for sub in f.SUBSISTEMAS]
    return _parquet(
        pa.table(
            {
                "id_subsistema": [l[0] for l in linhas],
                "ear_data": pa.array([datetime(l[1].year, l[1].month, l[1].day) for l in linhas], pa.timestamp("ns")),
                "ear_max_subsistema": ["200"] * len(linhas),
                "ear_verif_subsistema_mwmes": [str(2 * l[2]) for l in linhas],
                "ear_verif_subsistema_percentual": [str(l[2]) for l in linhas],
            }
        )
    )


def _cortes(por_dia):
    """Corte eólico numa só usina, às 10h, com por_dia[dia] MWh."""
    dias = sorted(por_dia)
    n = len(dias)
    return _parquet(
        pa.table(
            {
                "id_subsistema": ["NE"] * n,
                "id_estado": ["RN"] * n,
                "nom_usina": ["Usina"] * n,
                "id_ons": ["X"] * n,
                "ceg": ["-"] * n,
                "din_instante": pa.array([datetime(d.year, d.month, d.day, 23, 30) for d in dias], pa.timestamp("ns")),
                "cod_razaorestricao": ["ENE"] * n,
                "cod_origemrestricao": ["SIS"] * n,
                "val_geracao": ["10"] * n,
                "val_geracaolimitada": ["10"] * n,
                "val_disponibilidade": ["1000"] * n,
                "val_geracaoreferencia": [str(10 + 2 * por_dia[d]) for d in dias],
                "val_geracaonaorealizadaapurada": [str(2 * por_dia[d]) for d in dias],
                "val_geracaonaorealizadaapuradafinal": [str(2 * por_dia[d]) for d in dias],
                "num_minutos_restricao": [30] * n,
            }
        )
    )


def _geracao(valores):
    """Geração de usinas hidráulicas do SE, na última hora de 24/12/2026, na ordem dada."""
    n = len(valores)
    return _parquet(
        pa.table(
            {
                "din_instante": pa.array([datetime(2026, 12, 24, 23)] * n, pa.timestamp("ns")),
                "id_subsistema": ["SE"] * n,
                "id_estado": ["MG"] * n,
                "cod_modalidadeoperacao": ["TIPO I"] * n,
                "nom_tipousina": ["HIDROELÉTRICA"] * n,
                "nom_usina": ["Usina"] * n,
                "id_ons": [f"U{v}" for v in valores],
                "val_geracao": valores,
            }
        )
    )


def _dias(primeiro, ultimo):
    return [primeiro + timedelta(days=k) for k in range((ultimo - primeiro).days + 1)]


class Listagem(unittest.TestCase):
    def test_segue_as_paginas_e_le_etag_data_e_tamanho(self):
        pasta = f"dataset/{f.EAR.pasta}/"
        paginas = [
            _pagina([(pasta, "x", 0), (pasta + "EAR_2025.csv", "c", 1), (pasta + "EAR_2025.parquet", "a1", 10)], "abc/+="),
            _pagina([(pasta + "EAR_2026.parquet", "b2-3", 20)]),
        ]
        pedidos = []
        arquivos = baixar.listar_bucket(f.EAR, lambda url: (pedidos.append(url), paginas[len(pedidos) - 1])[1])
        self.assertEqual([(a.nome, a.etag, a.tamanho) for a in arquivos], [("EAR_2025.parquet", "a1", 10), ("EAR_2026.parquet", "b2-3", 20)])
        self.assertEqual(arquivos[0].modificado, datetime(2026, 12, 25, 15, 1, 23, tzinfo=timezone.utc))
        self.assertTrue(arquivos[0].url.endswith(f"/{pasta}EAR_2025.parquet"))
        self.assertIn("list-type=2", pedidos[0])
        self.assertIn("continuation-token=abc%2F%2B%3D", pedidos[1])

    def test_pasta_sem_parquet_e_erro_de_rede(self):
        with self.assertRaises(baixar.ErroDeRede):
            baixar.listar_bucket(f.EAR, lambda url: _pagina([]))

    def test_todo_conjunto_tem_pasta(self):
        self.assertEqual(len({c.pasta for c in f.CONJUNTOS}), len(f.CONJUNTOS))


class Fonte:
    """O bucket simulado: conteúdo por arquivo, com ETag do conteúdo, e os downloads pedidos."""

    def __init__(self):
        self.arquivos: dict[tuple[str, str], tuple[bytes, datetime]] = {}
        self.baixados: list[str] = []
        self.fora: set[str] = set()

    def publicar(self, conjunto, nome, conteudo, quando):
        self.arquivos[(conjunto.id, nome)] = (conteudo, quando)

    def listar(self, conjunto):
        if conjunto.id in self.fora:
            raise baixar.ErroDeRede("sem resposta")
        return [
            baixar.ArquivoFonte(n, f"https://h/{n}", *baixar.periodo(n), etag=hashlib.md5(c).hexdigest(), modificado=q, tamanho=len(c))
            for (cid, n), (c, q) in self.arquivos.items()
            if cid == conjunto.id
        ]

    def obter(self, url):
        nome = url.rsplit("/", 1)[-1]
        self.baixados.append(nome)
        return next(c for (_, n), (c, _) in self.arquivos.items() if n == nome)


class Revisoes(unittest.TestCase):
    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp())
        self.fonte = Fonte()
        self.agora = datetime(2026, 12, 25, 16, 10, tzinfo=timezone.utc)
        cedo = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
        self.fonte.publicar(f.EAR, "EAR_2023.parquet", _ear(_dias(date(2023, 1, 1), date(2023, 12, 31)), lambda d: 50), cedo)
        self.fonte.publicar(f.EAR, "EAR_2026.parquet", _ear(_dias(date(2026, 1, 1), date(2026, 12, 24)), lambda d: 60), cedo)
        self.fonte.publicar(f.CORTE_EOLICA, "CORTE_2026_12.parquet", _cortes({d: 100 for d in _dias(date(2026, 12, 1), date(2026, 12, 24))}), cedo)
        self.somente = (f.CORTE_EOLICA.id, f.EAR.id)

    def coletar(self, **kw):
        self.fonte.baixados.clear()
        self.agora += timedelta(hours=1)
        return coletar(self.raiz, self.agora, somente=self.somente, obter=self.fonte.obter, listar=self.fonte.listar, tentativa=1, **kw)

    def ler(self, caminho):
        texto = (self.raiz / caminho).read_text(encoding="utf-8")
        return list(csv.DictReader(l for l in texto.splitlines() if not l.startswith("#")))

    def test_sem_novidade_nao_baixa_nada_nem_muda_serie(self):
        self.coletar()
        antes = {p: p.read_bytes() for p in (self.raiz / "series").rglob("*") if p.is_file()}
        resultado = self.coletar()
        self.assertEqual(self.fonte.baixados, [])
        self.assertFalse(resultado.mudou)
        self.assertEqual(antes, {p: p.read_bytes() for p in (self.raiz / "series").rglob("*") if p.is_file()})
        self.assertFalse((self.raiz / "revisoes" / "2026.csv").exists(), "a primeira carga não é revisão")

    def test_arquivo_de_2023_alterado_e_percebido_baixado_e_registrado(self):
        self.coletar()
        novo = _ear(_dias(date(2023, 1, 1), date(2023, 12, 31)), lambda d: 52 if d.month == 3 else 50)
        self.fonte.publicar(f.EAR, "EAR_2023.parquet", novo, self.agora + timedelta(minutes=5))
        resultado = self.coletar()
        self.assertEqual(self.fonte.baixados, ["EAR_2023.parquet"])
        self.assertTrue(resultado.mudou)
        marco = [l["ear_percentual"] for l in saida.ler(self.raiz, s.EAR_DIARIO, 2023) if l["data"].month == 3]
        self.assertEqual(set(marco), {52.0})
        linha = next(l for l in self.ler("revisoes/2026.csv") if l["grandeza"] == "ear_percentual")
        self.assertEqual((linha["conjunto"], linha["serie"], linha["arquivo"]), (f.EAR.id, "ear-diario", "EAR_2023.parquet"))
        self.assertEqual((linha["primeiro_dia"], linha["ultimo_dia"], linha["dias_alterados"]), ("2023-03-01", "2023-03-31", "31"))
        self.assertEqual((linha["soma_antes"], linha["soma_depois"], linha["maior_diferenca"]), (str(50.0 * 4 * 31), str(52.0 * 4 * 31), "2.0"))
        self.assertNotEqual(linha["sha_antes"], linha["sha_depois"])
        self.assertTrue(any("2,00 pontos percentuais" in r for r in resultado.revisoes_relevantes))
        self.assertEqual(linha["relevante"], "sim")

    def test_dia_novo_nao_e_revisao_e_buraco_preenchido_e(self):
        dias = [d for d in _dias(date(2026, 1, 1), date(2026, 12, 23)) if d != date(2026, 5, 30)]
        self.fonte.publicar(f.EAR, "EAR_2026.parquet", _ear(dias, lambda d: 60), self.agora)
        self.coletar()
        self.fonte.publicar(f.EAR, "EAR_2026.parquet", _ear(dias + [date(2026, 12, 24)], lambda d: 60), self.agora + timedelta(minutes=5))
        self.coletar()
        self.assertFalse((self.raiz / "revisoes" / "2026.csv").exists(), "um dia novo no fim da série não é revisão")
        self.fonte.publicar(f.EAR, "EAR_2026.parquet", _ear(_dias(date(2026, 1, 1), date(2026, 12, 24)), lambda d: 60), self.agora + timedelta(minutes=5))
        self.coletar()
        self.assertEqual({(l["primeiro_dia"], l["dias_alterados"]) for l in self.ler("revisoes/2026.csv")}, {("2026-05-30", "1")})

    def test_historico_dos_cortes_por_dia(self):
        self.coletar()
        dias = {d: 100 for d in _dias(date(2026, 12, 1), date(2026, 12, 24))}
        dias[date(2026, 12, 20)], dias[date(2026, 12, 5)] = 130, 90
        self.fonte.publicar(f.CORTE_EOLICA, "CORTE_2026_12.parquet", _cortes(dias), self.agora + timedelta(minutes=5))
        self.coletar()
        historico = self.ler("revisoes/cortes-por-dia.csv")
        self.assertEqual(min(l["data"] for l in historico), "2026-12-19", "antes de 19/12 a primeira publicação não foi vista")
        self.assertEqual([l["valor_mwh"] for l in historico if l["data"] == "2026-12-20"], ["100.0", "130.0"])
        self.assertEqual(len([l for l in historico if l["data"] == "2026-12-21"]), 1, "sem mudança, nenhum registro novo")
        self.assertEqual([l["valor_final_mwh"] for l in historico if l["data"] == "2026-12-20"], ["100.0", "130.0"])

    def test_corte_final_muda_sozinho_ou_nao_existe(self):
        def linha(hora, valor, final):
            return {"instante": datetime(2026, 12, 20, hora), "fonte": "solar", "energia_nao_gerada_mwh": valor, "energia_nao_gerada_final_mwh": final}

        chave = ("2026-12-20", "solar")
        antes = [{"data": chave[0], "fonte": chave[1], "coletado_em": "x", "valor_mwh": "30.0", "commit": "", "valor_final_mwh": ""}]
        self.assertEqual(revisoes.totais_por_dia([linha(1, 10.0, 8.0), linha(2, 20.0, 15.5)]), {chave: (30.0, 23.5)})
        self.assertEqual(revisoes.totais_por_dia([linha(1, 10.0, 8.0), linha(2, 20.0, None)]), {chave: (30.0, None)}, "sem uma parte, não há total")
        self.assertEqual(revisoes.acrescentar(antes, {chave: (30.0, None)}, "y"), [])
        self.assertEqual([l["valor_final_mwh"] for l in revisoes.acrescentar(antes, {chave: (30.0, 23.5)}, "y")], [23.5])

    def test_revisao_de_dias_recentes_nao_e_relevante(self):
        self.coletar()
        dias = {d: 100 for d in _dias(date(2026, 12, 1), date(2026, 12, 24))}
        dias[date(2026, 12, 23)] = 400
        self.fonte.publicar(f.CORTE_EOLICA, "CORTE_2026_12.parquet", _cortes(dias), self.agora + timedelta(minutes=5))
        self.assertEqual(self.coletar().revisoes_relevantes, [], "o ONS revisa os cortes dos últimos dias em toda coleta")
        self.assertEqual({l["relevante"] for l in self.ler("revisoes/2026.csv")}, {"não"})
        dias[date(2026, 12, 5)] = 400
        self.fonte.publicar(f.CORTE_EOLICA, "CORTE_2026_12.parquet", _cortes(dias), self.agora + timedelta(minutes=5))
        motivos = self.coletar().revisoes_relevantes
        # As duas medidas do corte mudaram; a geração das usinas, não.
        self.assertEqual([m.split(",")[1].split(":")[0].strip() for m in motivos], ["energia_nao_gerada_mwh", "energia_nao_gerada_final_mwh"])

    def test_mesmo_conteudo_publicado_de_novo_nao_e_revisao(self):
        self.coletar()
        # Manifesto de antes desta versão: sem ETag nem data da fonte.
        caminho = self.raiz / "manifesto/ons" / f"{f.EAR.id}.json"
        manif = json.loads(caminho.read_text(encoding="utf-8"))
        for entrada in manif["arquivos"].values():
            entrada.pop("etag"), entrada.pop("modificado_na_fonte")
        caminho.write_text(json.dumps(manif), encoding="utf-8")
        # 2026 foi publicado de novo depois da coleta, igual; 2023 é o mesmo de antes dela.
        conteudo, _ = self.fonte.arquivos[(f.EAR.id, "EAR_2026.parquet")]
        self.fonte.publicar(f.EAR, "EAR_2026.parquet", conteudo, self.agora + timedelta(minutes=5))
        resultado = self.coletar()
        self.assertEqual(self.fonte.baixados, ["EAR_2026.parquet"], "o de 2023 não mudou depois da coleta: basta anotar o ETag")
        self.assertFalse(resultado.mudou)
        manif = json.loads(caminho.read_text(encoding="utf-8"))
        self.assertTrue(all("etag" in e for e in manif["arquivos"].values()))
        self.coletar()
        self.assertEqual(self.fonte.baixados, [])

    def test_mesmas_linhas_em_outra_ordem_nao_e_revisao(self):
        # O ONS regrava a geração a cada publicação, com as linhas em outra
        # ordem. Somadas em sequência, estas parcelas dão 471,075 numa ordem
        # e 471,074 na outra.
        parcelas = [7.731, 162.47, 281.751, 19.1225]
        self.somente = (f.GERACAO.id,)
        self.fonte.publicar(f.GERACAO, "GERACAO_2026_12.parquet", _geracao(parcelas), self.agora)
        self.coletar()
        self.assertEqual([l["geracao_mwmed"] for l in saida.ler(self.raiz, s.GERACAO_HORARIA, 2026)], [471.075])
        antes = {p: p.read_bytes() for p in (self.raiz / "series").rglob("*") if p.is_file()}
        self.fonte.publicar(f.GERACAO, "GERACAO_2026_12.parquet", _geracao(parcelas[::-1]), self.agora + timedelta(minutes=5))
        self.coletar()
        self.assertEqual(self.fonte.baixados, ["GERACAO_2026_12.parquet"])
        self.assertFalse((self.raiz / "revisoes" / "2026.csv").exists(), "nenhum valor da fonte mudou")
        self.assertEqual(antes, {p: p.read_bytes() for p in (self.raiz / "series").rglob("*") if p.is_file()})

    def test_versao_nova_com_menos_dias_e_recusada_ate_alguem_aceitar(self):
        self.coletar()
        antes = {p: p.read_bytes() for p in (self.raiz / "series").rglob("*") if p.is_file()}
        curto = _ear(_dias(date(2026, 1, 1), date(2026, 12, 10)), lambda d: 60)
        self.fonte.publicar(f.EAR, "EAR_2026.parquet", curto, self.agora + timedelta(minutes=5))
        resultado = self.coletar()
        self.assertEqual([(x["conjunto"], x["tipo"]) for x in resultado.falhas], [(f.EAR.id, "esquema")])
        self.assertIn("344 dias; a versão anterior tinha 358", resultado.falhas[0]["mensagem"])
        self.assertEqual(antes, {p: p.read_bytes() for p in (self.raiz / "series").rglob("*") if p.is_file()})
        self.assertEqual(self.coletar(carga_inicial=True).falhas, [], "a carga inicial, pedida à mão, aceita a versão da fonte")
        self.assertEqual(max(l["data"] for l in saida.ler(self.raiz, s.EAR_DIARIO, 2026)), date(2026, 12, 10))

    def test_um_conjunto_com_erro_nao_impede_os_outros(self):
        self.fonte.publicar(f.EAR, "EAR_2026.parquet", _parquet(pa.table({"x": [1]})), self.agora)
        resultado = self.coletar()
        self.assertEqual([(x["conjunto"], x["tipo"]) for x in resultado.falhas], [(f.EAR.id, "esquema")])
        self.assertTrue(saida.ler(self.raiz, s.CORTES_HORARIO, 2026))
        self.assertFalse((self.raiz / "series/ons/ear-diario").exists(), "2023 é válido, mas o conjunto grava inteiro ou não grava")
        self.assertFalse((self.raiz / "manifesto/ons" / f"{f.EAR.id}.json").exists())

    def test_fonte_fora_do_ar_num_conjunto(self):
        self.fonte.fora = {f.CORTE_EOLICA.id}
        resultado = self.coletar()
        self.assertEqual([x["tipo"] for x in resultado.falhas], ["rede"])
        self.assertTrue(saida.ler(self.raiz, s.EAR_DIARIO, 2026))

    def test_erro_ao_gravar_devolve_as_series(self):
        self.coletar()
        antes = {p: p.read_bytes() for p in (self.raiz / "series").rglob("*") if p.is_file()}
        self.fonte.publicar(f.EAR, "EAR_2023.parquet", _ear(_dias(date(2023, 1, 1), date(2023, 12, 31)), lambda d: 40), self.agora + timedelta(minutes=5))
        self.fonte.publicar(f.EAR, "EAR_2026.parquet", _ear(_dias(date(2026, 1, 1), date(2026, 12, 24)), lambda d: 40), self.agora + timedelta(minutes=5))
        original = saida.substituir_periodo

        def falha_no_segundo(raiz, serie, inicio, *resto):
            if inicio.year == 2026:
                raise OSError("disco cheio")
            return original(raiz, serie, inicio, *resto)

        saida.substituir_periodo = falha_no_segundo
        try:
            resultado = self.coletar()
        finally:
            saida.substituir_periodo = original
        self.assertEqual([x["tipo"] for x in resultado.falhas], ["interno"])
        self.assertEqual(antes, {p: p.read_bytes() for p in (self.raiz / "series").rglob("*") if p.is_file()})
        self.assertFalse((self.raiz / "revisoes" / "2026.csv").exists())


if __name__ == "__main__":
    unittest.main()
