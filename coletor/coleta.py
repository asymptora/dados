"""Uma coleta: percebe o que mudou na fonte, baixa, valida, agrega e grava.

A listagem do bucket traz o ETag de cada arquivo, de qualquer ano. Só o que
difere do manifesto é baixado, e o que muda num dia já coletado fica registrado
em revisoes/ (ver revisoes.py).

Cada conjunto é independente: todos os seus arquivos novos são validados e
agregados antes da primeira gravação, e ele entra inteiro ou não entra. A falha
de um conjunto fica em Resultado.falhas e não impede os outros de gravar.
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
from . import baixar, conferencia, estado, falhas, manifesto, qualidade, revisoes, saida
from . import fontes as f
from . import series as s
from .esquema import ErroDeEsquema, validar

#: Uma versão nova com menos linhas que esta fração da anterior é recusada.
MENOR_FRACAO = 0.9
#: Um dia novo muda a comparação dos vizinhos, também no ano ao lado.
VIZINHOS = timedelta(days=conferencia.RAIO)

Agregador = Callable[[list[dict]], list[dict]]

PRODUTOS: dict[str, list[tuple[s.Serie, Agregador, dict | None]]] = {
    f.CMO.id: [(s.CMO_HORARIO, ag.cmo_horario, None)],
    f.CARGA.id: [(s.CARGA_HORARIA, ag.carga_horaria, None)],
    f.GERACAO.id: [(s.GERACAO_HORARIA, ag.geracao_horaria, None)],
    f.CORTE_EOLICA.id: [
        (s.CORTES_USINA_DIARIO, lambda l: ag.cortes_usina_diario(l, "eolica"), {"fonte": "eolica"}),
        (s.CORTES_HORARIO, lambda l: ag.cortes_horario(l, "eolica"), {"fonte": "eolica"}),
        (s.GERACAO_APURADA_HORARIA, lambda l: ag.geracao_apurada_horaria(l, "eolica"), {"fonte": "eolica"}),
    ],
    f.CORTE_SOLAR.id: [
        (s.CORTES_USINA_DIARIO, lambda l: ag.cortes_usina_diario(l, "solar"), {"fonte": "solar"}),
        (s.CORTES_HORARIO, lambda l: ag.cortes_horario(l, "solar"), {"fonte": "solar"}),
        (s.GERACAO_APURADA_HORARIA, lambda l: ag.geracao_apurada_horaria(l, "solar"), {"fonte": "solar"}),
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
    #: Anos dos arquivos novos ou trocados, com os vizinhos: a qualidade deles é refeita.
    anos: list[int] = field(default_factory=list)
    #: Conjuntos verificados nesta coleta: todos, ou só os pedidos.
    conjuntos: list[str] = field(default_factory=list)
    gravados: list[str] = field(default_factory=list)
    anexos: list[str] = field(default_factory=list)
    atrasados: list[str] = field(default_factory=list)
    #: Conjuntos que não entraram: {"conjunto", "tipo" (rede, esquema ou interno), "mensagem"}.
    falhas: list[dict] = field(default_factory=list)
    #: Motivos das revisões que pedem atenção (revisoes.LIMITE_MES e LIMITE_EAR).
    revisoes_relevantes: list[str] = field(default_factory=list)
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

    @property
    def erro(self) -> dict | None:
        """As falhas num texto só, para as issues do workflow; None sem falha."""
        if not self.falhas:
            return None
        return {"tipo": self.falhas[0]["tipo"], "mensagem": "\n".join(f"{x['conjunto']}: {x['mensagem']}" for x in self.falhas)}

    def como_dict(self) -> dict:
        return {
            "janela": self.janela,
            "data": self.data,
            "tentativa": self.tentativa,
            "ultima_tentativa": self.tentativa == estado.TENTATIVAS,
            "rotulo": estado.rotulo(date.fromisoformat(self.data), self.janela, self.tentativa),
            "release": self.release,
            "anos": self.anos,
            "conjuntos": self.conjuntos,
            "mudou": self.mudou,
            "gravados": self.gravados,
            "anexos": self.anexos,
            "atrasados": self.atrasados,
            "gravar": self.gravar,
            "falhas": self.falhas,
            "erro": self.erro,
            "revisoes_relevantes": self.revisoes_relevantes,
            "mensagem": self.mensagem,
        }


@dataclass
class Novo:
    """Um arquivo novo ou trocado, já validado e agregado, à espera de gravação."""

    arquivo: baixar.ArquivoFonte
    sha: str
    bytes: int
    linhas: int
    dias: int
    cobre_ate: date | None
    anexo: Path
    # (série, linhas agregadas, escopo) de cada produto do conjunto.
    produtos: list[tuple[s.Serie, list[dict], dict | None]]


def _candidatos(arquivos: list[baixar.ArquivoFonte], conjunto: f.Conjunto, dia: date, manif: dict, tudo: bool):
    """Os arquivos do período coletado que podem ter mudado, e se o manifesto ganhou um ETag.

    Com ETag, a comparação vale para qualquer ano. Sem ele (links da página
    pública), restam o mês corrente e o anterior, como antes da listagem.
    """
    primeiro = datetime(conjunto.inicio.year, conjunto.inicio.month, 1)
    recente = datetime(dia.year - 1, 12, 1) if dia.month == 1 else datetime(dia.year, dia.month - 1, 1)
    ate = datetime(dia.year, dia.month, dia.day) + timedelta(days=1)
    escolhidos, anotou = [], False
    for a in arquivos:
        if a.fim <= primeiro or a.inicio >= ate:
            continue
        atual = manif["arquivos"].get(a.nome)
        if tudo or atual is None:
            escolhidos.append(a)
        elif a.etag is None:
            if a.fim > recente:
                escolhidos.append(a)
        elif atual.get("etag") is None and a.tamanho == atual["bytes"] and a.modificado < datetime.fromisoformat(atual["coletado_em"]):
            # Entrada de antes do ETag: a fonte não trocou o arquivo desde a
            # coleta, então a versão de agora é a que está aqui.
            _anotar(atual, a)
            anotou = True
        elif atual.get("etag") != a.etag:
            escolhidos.append(a)
    return escolhidos, anotou


def _anotar(entrada: dict, arquivo: baixar.ArquivoFonte) -> None:
    if arquivo.etag:
        entrada["etag"] = arquivo.etag
        entrada["modificado_na_fonte"] = arquivo.modificado.astimezone(estado.BRASILIA).isoformat(timespec="seconds")


def _conferir_tamanho(nome: str, linhas: int, dias: int, anterior: dict) -> None:
    """Recusa uma versão nova bem menor que a anterior: em geral é um envio
    incompleto da fonte, que apagaria dado bom."""
    if dias < anterior.get("dias", 0):
        raise ErroDeEsquema(f"{nome}: {dias} dias; a versão anterior tinha {anterior['dias']}")
    if linhas < MENOR_FRACAO * anterior.get("linhas", 0):
        raise ErroDeEsquema(f"{nome}: {linhas} linhas; a versão anterior tinha {anterior['linhas']}")


def _preparar(raiz: Path, conjunto: f.Conjunto, arquivo: baixar.ArquivoFonte, conteudo: bytes, sha: str, release: str, anterior: dict) -> Novo:
    """Valida e agrega um arquivo, e guarda o original em .bruto/, sem tocar nas séries."""
    tabela = pq.read_table(io.BytesIO(conteudo))
    linhas = validar(conjunto, tabela, arquivo.nome, arquivo.inicio.date(), arquivo.fim.date())
    produtos = [(serie, agregar(linhas), escopo) for serie, agregar, escopo in PRODUTOS[conjunto.id]]
    instantes = [l[conjunto.coluna_tempo] for l in linhas]
    instantes = [i if isinstance(i, datetime) else datetime(i.year, i.month, i.day) for i in instantes]
    dias = len({i.date() for i in instantes})
    _conferir_tamanho(arquivo.nome, len(linhas), dias, anterior)
    destino = raiz / ".bruto" / release / manifesto.nome_do_anexo(arquivo.nome, sha)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(conteudo)
    return Novo(arquivo, sha, len(conteudo), len(linhas), dias, estado.ultimo_dia_completo(instantes, conjunto.passo_minutos), destino, produtos)


def _aplicar(raiz: Path, conjunto: f.Conjunto, novos: list[Novo], manif: dict, agora: datetime, release: str):
    """Grava as séries de um conjunto; devolve (arquivos gravados, revisões, motivos).

    Se algo falha no meio, as séries voltam ao que eram.
    """
    hoje = agora.astimezone(estado.BRASILIA).date()
    originais: dict[Path, bytes] = {}
    pastas: set[Path] = set()
    gravados: list[str] = []
    mudancas: list[dict] = []
    motivos: list[str] = []
    entradas: dict[str, dict] = {}
    try:
        for novo in novos:
            a = novo.arquivo
            anterior = manif["arquivos"].get(a.nome)
            for serie, linhas, escopo in novo.produtos:
                if anterior:
                    antes = saida.ler_periodo(raiz, serie, a.inicio, a.fim, escopo)
                    achadas, relevantes = revisoes.comparar(serie, antes, [saida.como_gravada(serie, l) for l in linhas], hoje)
                    comum = {"conjunto": conjunto.id, "arquivo": a.nome, "sha_antes": anterior["sha256"], "sha_depois": novo.sha}
                    mudancas += [comum | m for m in achadas]
                    motivos += [f"{a.nome}: {r}" for r in relevantes]
                for ano in saida.anos(a.inicio, a.fim):
                    pasta = raiz / serie.pasta / f"{ano}"
                    if pasta not in pastas:
                        pastas.add(pasta)
                        originais |= {p: p.read_bytes() for p in saida.arquivos(raiz / serie.pasta, ano)}
                gravados += [str(p.relative_to(raiz)) for p in saida.substituir_periodo(raiz, serie, a.inicio, a.fim, linhas, escopo)]
            entradas[a.nome] = {
                "url": a.url,
                "sha256": novo.sha,
                "bytes": novo.bytes,
                "linhas": novo.linhas,
                "dias": novo.dias,
                "coletado_em": agora.astimezone(estado.BRASILIA).isoformat(timespec="seconds"),
                "cobre_ate": novo.cobre_ate.isoformat() if novo.cobre_ate else None,
                "release": release,
                "anexo": novo.anexo.name,
                "series": sorted({p[0].slug for p in novo.produtos}),
            }
            _anotar(entradas[a.nome], a)
    except Exception:
        for caminho in {p for pasta in pastas for p in pasta.glob("*.csv")} - originais.keys():
            caminho.unlink()
        for caminho, conteudo in originais.items():
            caminho.write_bytes(conteudo)
        raise
    manif["arquivos"] |= entradas
    return gravados, mudancas, motivos


def _carga_liquida(raiz: Path, anos: set[int]) -> list[Path]:
    gravados: list[Path] = []
    for ano in sorted(anos):
        if ano < ag.INICIO_CARGA_LIQUIDA.year:
            continue
        vespera = datetime(ano, 1, 1) - timedelta(hours=24)
        carga = [l for l in saida.ler(raiz, s.CARGA_HORARIA, ano - 1) if l["instante"] >= vespera]
        carga += saida.ler(raiz, s.CARGA_HORARIA, ano)
        # Os anos vizinhos entram na conferência: um dia de janeiro é comparado
        # com os do fim de dezembro.
        geracao = [l for a in (ano - 1, ano, ano + 1) for l in saida.ler(raiz, s.GERACAO_HORARIA, a)]
        faltas = conferencia.faltas_da_geracao(geracao, ag.PARCELAS)
        linhas = [l for l in ag.carga_liquida(carga, geracao, faltas) if l["instante"].year == ano]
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
    """Uma coleta. Com carga_inicial, todo arquivo é baixado de novo, mesmo com o ETag igual."""
    dia, rotulo = estado.janela(agora)
    local = agora.astimezone(estado.BRASILIA)
    resultado = Resultado(rotulo, dia.isoformat(), tentativa, f"dados-{local:%Y-%m}")
    conjuntos = [c for c in f.CONJUNTOS if not somente or c.id in somente]
    resultado.conjuntos = [c.id for c in conjuntos]
    manifestos = {c.id: manifesto.carregar(raiz, c) for c in f.CONJUNTOS}
    anos_carga_liquida: set[int] = set()
    mudancas: list[dict] = []

    for conjunto in conjuntos:
        manif = manifestos[conjunto.id]
        novos: list[Novo] = []
        iguais: list[baixar.ArquivoFonte] = []
        try:
            candidatos, anotou = _candidatos(listar(conjunto), conjunto, dia, manif, carga_inicial)
            for arquivo in candidatos:
                conteudo = obter(arquivo.url)
                sha = hashlib.sha256(conteudo).hexdigest()
                if manif["arquivos"].get(arquivo.nome, {}).get("sha256") == sha:
                    iguais.append(arquivo)
                    continue
                # Na carga inicial, pedida por uma pessoa, vale a versão da fonte.
                anterior = {} if carga_inicial else manif["arquivos"].get(arquivo.nome, {})
                novos.append(_preparar(raiz, conjunto, arquivo, conteudo, sha, resultado.release, anterior))
            gravados, achadas, motivos = _aplicar(raiz, conjunto, novos, manif, agora, resultado.release)
        except Exception as erro:
            # O conjunto fica como estava; os outros seguem.
            for novo in novos:
                novo.anexo.unlink(missing_ok=True)
            resultado.falhas.append({"conjunto": conjunto.id, **falhas.descrever(erro)})
            manifestos[conjunto.id] = manifesto.carregar(raiz, conjunto)
            continue
        resultado.gravados += gravados
        resultado.anexos += [str(n.anexo.relative_to(raiz)) for n in novos]
        resultado.revisoes_relevantes += motivos
        mudancas += achadas
        for arquivo in iguais:
            entrada = manif["arquivos"][arquivo.nome]
            antes = dict(entrada)
            _anotar(entrada, arquivo)
            anotou = anotou or entrada != antes
        resultado.anos = sorted({*resultado.anos, *(a for n in novos for a in saida.anos(n.arquivo.inicio - VIZINHOS, n.arquivo.fim + VIZINHOS))})
        if novos or anotou:
            # Um manifesto que só ganhou ETag é gravado, e não conta como novidade.
            manifesto.salvar(raiz, conjunto, manif)
        if conjunto.id in (f.CARGA.id, f.GERACAO.id):
            for novo in novos:
                anos_carga_liquida.update(saida.anos(novo.arquivo.inicio, novo.arquivo.fim))

    if len(resultado.falhas) == len(conjuntos):
        # Nada entrou: o estado anterior continua valendo.
        resultado.novidade = False
        _resumir(raiz, resultado)
        return resultado

    if anos_carga_liquida:
        resultado.gravados += [str(p.relative_to(raiz)) for p in _carga_liquida(raiz, anos_carga_liquida)]
    try:
        resultado.gravados += [str(p.relative_to(raiz)) for p in qualidade.marcar_series(raiz, resultado.anos)]
    except Exception as erro:
        # Os dados entram sem a marca, e a issue diz por quê.
        resultado.falhas.append({"conjunto": "qualidade", **falhas.descrever(erro)})

    resultado.novidade = bool(resultado.gravados or resultado.anexos)
    if resultado.novidade:
        registros = [revisoes.registrar(raiz, mudancas, local), revisoes.registrar_cortes(raiz, local)]
        resultado.gravados += [str(p.relative_to(raiz)) for p in registros if p]
        resultado.gravados += [str(manifesto.caminho(raiz, c).relative_to(raiz)) for c in conjuntos if manifesto.caminho(raiz, c).exists()]

    coberturas = {c: manifesto.cobertura(m) for c, m in manifestos.items()}
    anterior = estado.carregar(raiz)
    situacao = estado.montar(agora, dia, rotulo, tentativa, coberturas, novidade=resultado.mudou, anterior=anterior)
    resultado.atrasados = [cid for cid, v in situacao["conjuntos"].items() if not v["em_dia"]]
    # Sem novidade, o estado ainda é gravado uma vez por janela, para que o
    # site mostre a verificação e nunca pareça parado.
    if resultado.mudou or estado.nova_janela(anterior, dia, rotulo):
        resultado.gravar = True
        resultado.gravados.append(str(estado.salvar(raiz, situacao).relative_to(raiz)))

    resultado.gravados = sorted(set(resultado.gravados))
    _resumir(raiz, resultado)
    return resultado


def _resumir(raiz: Path, resultado: Resultado) -> None:
    resumo = raiz / ".bruto" / "resumo.json"
    resumo.parent.mkdir(parents=True, exist_ok=True)
    resumo.write_text(json.dumps(resultado.como_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
