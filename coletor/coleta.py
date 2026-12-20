"""Uma coleta: baixa, valida, agrega e grava, ou não grava nada.

Na rotina, todos os arquivos novos são validados antes da primeira gravação:
se um deles não corresponde ao esquema, a coleta para sem tocar em nenhum
arquivo. Na carga inicial, os arquivos são processados um a um para caber na
memória; um erro interrompe o workflow antes do commit, então nada é gravado
no repositório.
"""

from __future__ import annotations

import hashlib
import io
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable

import pyarrow as pa
import pyarrow.parquet as pq

from . import agregacao as ag
from . import baixar, estado, manifesto, saida
from . import fontes as f
from . import series as s
from .esquema import validar

Agregador = Callable[[list[dict]], list[dict]]

PRODUTOS: dict[str, list[tuple[s.Serie, Agregador, dict | None]]] = {
    f.CMO.id: [(s.CMO_HORARIO, ag.cmo_horario, None)],
    f.CARGA.id: [(s.CARGA_HORARIA, ag.carga_horaria, None)],
    f.GERACAO.id: [(s.GERACAO_HORARIA, ag.geracao_horaria, None)],
    f.CORTE_EOLICA.id: [
        (s.CORTES_USINA_DIARIO, lambda l: ag.cortes_usina_diario(l, "eolica"), {"fonte": "eolica"}),
        (s.CORTES_HORARIO, lambda l: ag.cortes_horario(l, "eolica"), {"fonte": "eolica"}),
    ],
    f.CORTE_SOLAR.id: [
        (s.CORTES_USINA_DIARIO, lambda l: ag.cortes_usina_diario(l, "solar"), {"fonte": "solar"}),
        (s.CORTES_HORARIO, lambda l: ag.cortes_horario(l, "solar"), {"fonte": "solar"}),
    ],
    f.EAR.id: [(s.EAR_DIARIO, ag.ear_diario, None)],
    f.ENA.id: [(s.ENA_DIARIO, ag.ena_diario, None)],
    f.INTERCAMBIO.id: [(s.INTERCAMBIO_HORARIO, ag.intercambio_horario, None)],
}


@dataclass
class Resultado:
    janela: str
    data: str
    tentativa: int | None
    release: str
    gravados: list[str] = field(default_factory=list)
    anexos: list[str] = field(default_factory=list)
    atrasados: list[str] = field(default_factory=list)
    #: O estado foi gravado: com dados novos ou na primeira verificação da janela.
    gravar: bool = False

    #: Dados novos na fonte, fixado antes de gravar o estado.
    novidade: bool | None = None

    @property
    def mudou(self) -> bool:
        # Um bruto novo também é mudança: o manifesto registra o novo hash,
        # mesmo quando as séries agregadas ficam iguais. O estado gravado
        # sozinho, sem novidade, não é mudança de dados.
        if self.novidade is not None:
            return self.novidade
        return bool(self.gravados or self.anexos)

    @property
    def mensagem(self) -> str:
        """Mensagem do commit: o rótulo, e "sem novidade na fonte" quando só o estado muda."""
        base = estado.rotulo(date.fromisoformat(self.data), self.janela, self.tentativa)
        return base if self.mudou else f"{base}, sem novidade na fonte"

    def como_dict(self) -> dict:
        return {
            "janela": self.janela,
            "data": self.data,
            "tentativa": self.tentativa,
            "ultima_tentativa": self.tentativa == estado.TENTATIVAS,
            "rotulo": estado.rotulo(date.fromisoformat(self.data), self.janela, self.tentativa),
            "release": self.release,
            "mudou": self.mudou,
            "gravados": self.gravados,
            "anexos": self.anexos,
            "atrasados": self.atrasados,
            "gravar": self.gravar,
            "mensagem": self.mensagem,
        }


def _selecionar(arquivos: list[baixar.ArquivoFonte], conjunto: f.Conjunto, dia: date, carga_inicial: bool):
    if carga_inicial:
        desde = datetime(conjunto.inicio.year, conjunto.inicio.month, 1)
    else:
        # O mês corrente e o anterior: pega as revisões recentes e a virada do ano.
        anterior = date(dia.year - 1, 12, 1) if dia.month == 1 else date(dia.year, dia.month - 1, 1)
        desde = datetime(anterior.year, anterior.month, 1)
    ate = datetime(dia.year, dia.month, dia.day) + timedelta(days=1)
    return [a for a in arquivos if a.fim > desde and a.inicio < ate]


def _processar(
    raiz: Path,
    conjunto: f.Conjunto,
    arquivo: baixar.ArquivoFonte,
    conteudo: bytes,
    sha: str,
    tabela: pa.Table,
    linhas: list[dict],
    manif: dict,
    agora: datetime,
    resultado: Resultado,
) -> None:
    for serie, agregar, escopo in PRODUTOS[conjunto.id]:
        gravados = saida.substituir_periodo(raiz, serie, arquivo.inicio, arquivo.fim, agregar(linhas), escopo)
        resultado.gravados += [str(p.relative_to(raiz)) for p in gravados]

    anexo = manifesto.nome_do_anexo(arquivo.nome, sha)
    destino = raiz / ".bruto" / resultado.release / anexo
    destino.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(tabela, destino, compression="zstd")
    resultado.anexos.append(str(destino.relative_to(raiz)))

    instantes = [l[conjunto.coluna_tempo] for l in linhas]
    instantes = [i if isinstance(i, datetime) else datetime(i.year, i.month, i.day) for i in instantes]
    cobre = estado.ultimo_dia_completo(instantes, conjunto.passo_minutos)
    manif["arquivos"][arquivo.nome] = {
        "url": arquivo.url,
        "sha256": sha,
        "bytes": len(conteudo),
        "coletado_em": agora.astimezone(estado.BRASILIA).isoformat(timespec="seconds"),
        "cobre_ate": cobre.isoformat() if cobre else None,
        "release": resultado.release,
        "anexo": anexo,
        "series": sorted({p[0].slug for p in PRODUTOS[conjunto.id]}),
    }


def _carga_liquida(raiz: Path, anos: set[int]) -> list[Path]:
    gravados: list[Path] = []
    for ano in sorted(anos):
        if ano < ag.INICIO_CARGA_LIQUIDA.year:
            continue
        vespera = datetime(ano, 1, 1) - timedelta(hours=24)
        carga = [l for l in saida.ler(raiz, s.CARGA_HORARIA, ano - 1) if l["instante"] >= vespera]
        carga += saida.ler(raiz, s.CARGA_HORARIA, ano)
        geracao = [l for l in saida.ler(raiz, s.GERACAO_HORARIA, ano - 1) if l["instante"] >= vespera]
        geracao += saida.ler(raiz, s.GERACAO_HORARIA, ano)
        linhas = [l for l in ag.carga_liquida(carga, geracao) if l["instante"].year == ano]
        gravados += saida.substituir_periodo(
            raiz, s.CARGA_LIQUIDA_HORARIA, datetime(ano, 1, 1), datetime(ano + 1, 1, 1), linhas
        )
    return gravados


def coletar(
    raiz: Path,
    agora: datetime,
    carga_inicial: bool = False,
    somente: tuple[str, ...] = (),
    obter: Callable[[str], bytes] = baixar.obter,
    listar: Callable[[f.Conjunto], list[baixar.ArquivoFonte]] = baixar.listar,
    tentativa: int | None = None,
) -> Resultado:
    dia, rotulo = estado.janela(agora)
    local = agora.astimezone(estado.BRASILIA)
    resultado = Resultado(rotulo, dia.isoformat(), tentativa, f"dados-{local:%Y-%m}")
    conjuntos = [c for c in f.CONJUNTOS if not somente or c.id in somente]
    manifestos = {c.id: manifesto.carregar(raiz, c) for c in conjuntos}
    anos_carga_liquida: set[int] = set()

    def novidades(conjunto: f.Conjunto):
        for arquivo in _selecionar(listar(conjunto), conjunto, dia, carga_inicial):
            conteudo = obter(arquivo.url)
            sha = hashlib.sha256(conteudo).hexdigest()
            atual = manifestos[conjunto.id]["arquivos"].get(arquivo.nome, {})
            if atual.get("sha256") == sha:
                continue
            tabela = pq.read_table(io.BytesIO(conteudo))
            yield arquivo, conteudo, sha, tabela, validar(conjunto, tabela, arquivo.nome, arquivo.inicio.date())

    def aplicar(conjunto, arquivo, conteudo, sha, tabela, linhas):
        _processar(raiz, conjunto, arquivo, conteudo, sha, tabela, linhas, manifestos[conjunto.id], agora, resultado)
        if conjunto.id in (f.CARGA.id, f.GERACAO.id):
            anos_carga_liquida.update(range(arquivo.inicio.year, (arquivo.fim - timedelta(seconds=1)).year + 1))

    if carga_inicial:
        for conjunto in conjuntos:
            for item in novidades(conjunto):
                aplicar(conjunto, *item)
    else:
        # Valida tudo antes de gravar qualquer coisa.
        pendentes = [(c, *item) for c in conjuntos for item in novidades(c)]
        for item in pendentes:
            aplicar(*item)

    if anos_carga_liquida:
        resultado.gravados += [str(p.relative_to(raiz)) for p in _carga_liquida(raiz, anos_carga_liquida)]

    coberturas = {}
    for conjunto in f.CONJUNTOS:
        manif = manifestos.get(conjunto.id) or manifesto.carregar(raiz, conjunto)
        coberturas[conjunto.id] = manifesto.cobertura(manif)
    resultado.novidade = bool(resultado.gravados or resultado.anexos)
    anterior = estado.carregar(raiz)
    situacao = estado.montar(agora, dia, rotulo, tentativa, coberturas, novidade=resultado.mudou, anterior=anterior)
    resultado.atrasados = [cid for cid, v in situacao["conjuntos"].items() if not v["em_dia"]]

    if resultado.mudou:
        for conjunto in conjuntos:
            resultado.gravados.append(str(manifesto.salvar(raiz, conjunto, manifestos[conjunto.id]).relative_to(raiz)))
    # Sem novidade, o estado ainda é gravado uma vez por janela, para que o
    # site mostre a verificação e nunca pareça parado.
    if resultado.mudou or estado.nova_janela(anterior, dia, rotulo):
        resultado.gravar = True
        resultado.gravados.append(str(estado.salvar(raiz, situacao).relative_to(raiz)))

    resultado.gravados = sorted(set(resultado.gravados))
    resumo = raiz / ".bruto" / "resumo.json"
    resumo.parent.mkdir(parents=True, exist_ok=True)
    resumo.write_text(json.dumps(resultado.como_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return resultado
