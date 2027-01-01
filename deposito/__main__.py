"""Prepara no Zenodo o rascunho de uma versão dos dados. Não publica.

    python -m deposito --commit SHA            # monta o arquivo e mostra os metadados, sem rede
    python -m deposito --commit SHA --enviar   # cria o rascunho e envia o arquivo

O rascunho pode ser apagado; o DOI publicado, não. Por isso a publicação é feita por
uma pessoa, na tela do Zenodo, depois da aprovação dos dois autores. A chave vem de
ZENODO_TOKEN e não é impressa.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
CITACAO = RAIZ / "CITATION.cff"
VERSOES = RAIZ / "deposito" / "versoes.json"
#: O que quem usa uma versão precisa saber, como um erro da anterior. Vai na descrição dela.
NOTAS = RAIZ / "deposito" / "notas.json"
ZENODO = "https://zenodo.org"
COMUNIDADE = "asymptora"
VERSAO = re.compile(r"20\d\d\.(0[1-9]|1[0-2])")
COMMIT = re.compile(r"[0-9a-f]{40}")


class Recusa(Exception):
    """Algo que impede o rascunho, dito para quem vai corrigir."""


def le_citacao(texto: str) -> dict:
    citacao = yaml.safe_load(texto)
    if not VERSAO.fullmatch(str(citacao["version"])):
        raise Recusa(f"versão {citacao['version']!r} fora do formato AAAA.MM no CITATION.cff")
    return citacao


def le_notas(texto: str) -> dict[str, str]:
    notas = json.loads(texto)
    for versao, nota in notas.items():
        if not VERSAO.fullmatch(versao) or not isinstance(nota, str) or not nota.strip():
            raise Recusa(f"nota da versão {versao!r} vazia ou fora do formato em deposito/notas.json")
    return notas


def metadados(citacao: dict, commit: str, notas: dict[str, str] | None = None) -> dict:
    """Metadados do depósito. Autores, título, versão e resumo são os do CITATION.cff."""
    codigo = citacao["repository-code"]
    arvore = f"{codigo}/tree/{commit}"
    descricao = [
        citacao["abstract"].strip(),
        "Em português: séries públicas do ONS, da CCEE e da ANEEL, com o código da coleta e dos "
        "indicadores. A licença de cada pasta está no README.md, e a de cada série, no topo do arquivo.",
        *([notas[str(citacao["version"])]] if notas and str(citacao["version"]) in notas else []),
        f"Commit: {commit}.",
    ]
    return {
        "upload_type": "dataset",
        "title": citacao["title"],
        "version": str(citacao["version"]),
        "publication_date": str(citacao["date-released"]),
        "description": "".join(f"<p>{html.escape(p, quote=False)}</p>" for p in descricao),
        "creators": [
            {
                "name": f"{a['family-names']}, {a['given-names']}",
                "affiliation": a["affiliation"],
                "orcid": a["orcid"].removeprefix("https://orcid.org/"),
            }
            for a in citacao["authors"]
        ],
        "keywords": citacao["keywords"],
        "access_right": "open",
        "license": citacao["license"].lower(),
        "language": "por",
        "communities": [{"identifier": COMUNIDADE}],
        "related_identifiers": [
            {"identifier": arvore, "relation": "isDerivedFrom", "resource_type": "dataset"},
            {"identifier": "https://github.com/asymptora/metodos", "relation": "isSourceOf", "resource_type": "software"},
        ],
        "notes": "Series derived from ANEEL data (series/aneel/) are under the Open Database License (ODbL) 1.0. "
        "The code is under the MIT license.",
        "prereserve_doi": True,
    }


def anterior(registro: dict, versao: str) -> int | None:
    """Número do último depósito publicado, de onde sai a versão nova."""
    if any(v["versao"] == versao for v in registro["versoes"]):
        raise Recusa(f"a versão {versao} já está em deposito/versoes.json")
    return registro["versoes"][-1]["deposito"] if registro["versoes"] else None


def monta_arquivo(commit: str, versao: str, destino: Path, raiz: Path = RAIZ) -> Path:
    """Os arquivos do commit, como estão no git, com o CITATION.cff desta versão."""
    nome = f"asymptora-dados-{versao}"
    arquivo = destino / f"{nome}.zip"
    destino.mkdir(parents=True, exist_ok=True)
    no_commit = subprocess.run(["git", "cat-file", "-e", f"{commit}:CITATION.cff"], cwd=raiz, capture_output=True).returncode == 0
    extra = [] if no_commit else [f"--prefix={nome}/", f"--add-file={raiz / 'CITATION.cff'}"]
    subprocess.run(["git", "archive", "--format=zip", *extra, f"--prefix={nome}/", f"--output={arquivo}", commit], cwd=raiz, check=True)
    return arquivo


def _pede(metodo: str, endereco: str, chave: str, corpo=None, tipo: str = "application/json", tamanho: int | None = None):
    if not endereco.startswith(f"{ZENODO}/"):
        raise Recusa(f"endereço fora do Zenodo: {endereco}")
    cabecalhos = {"Authorization": f"Bearer {chave}", "Accept": "application/json", "User-Agent": "Asymptora-dados/1.0 (higor@asymptora.com)"}
    if corpo is not None:
        cabecalhos["Content-Type"] = tipo
    if tamanho is not None:
        cabecalhos["Content-Length"] = str(tamanho)
    pedido = urllib.request.Request(endereco, data=corpo, method=metodo, headers=cabecalhos)
    try:
        with urllib.request.urlopen(pedido, timeout=300) as resposta:
            texto = resposta.read()
    except urllib.error.HTTPError as erro:
        raise Recusa(f"{metodo} {endereco.split('?')[0]}: {erro.code} {erro.read(600).decode('utf-8', 'replace')}") from None
    return json.loads(texto) if texto else {}


def envia(arquivo: Path, dados: dict, ultimo: int | None, chave: str, pede=_pede) -> dict:
    """Cria o rascunho, troca os arquivos e grava os metadados. Devolve o rascunho relido."""
    base = f"{ZENODO}/api/deposit/depositions"
    if ultimo is None:
        rascunho = pede("POST", base, chave, b"{}")
    else:
        original = pede("POST", f"{base}/{ultimo}/actions/newversion", chave, b"{}")
        rascunho = pede("GET", original["links"]["latest_draft"], chave)
    if rascunho.get("submitted"):
        raise Recusa("o Zenodo devolveu um depósito já publicado no lugar do rascunho")
    endereco = f"{base}/{rascunho['id']}"
    # A versão nova chega com os arquivos da anterior.
    for antigo in rascunho.get("files", []):
        pede("DELETE", f"{endereco}/files/{antigo['id']}", chave)
    with arquivo.open("rb") as f:
        enviado = pede("PUT", f"{rascunho['links']['bucket']}/{arquivo.name}", chave, f, "application/octet-stream", arquivo.stat().st_size)
    with arquivo.open("rb") as f:
        esperado = hashlib.file_digest(f, "md5").hexdigest()
    if enviado["checksum"].removeprefix("md5:") != esperado:
        raise Recusa("o arquivo no Zenodo não é igual ao enviado")
    pede("PUT", endereco, chave, json.dumps({"metadata": dados}).encode())
    return pede("GET", endereco, chave)


def main(argumentos: list[str] | None = None) -> int:
    opcoes = argparse.ArgumentParser(prog="python -m deposito", description="Prepara o rascunho no Zenodo. Não publica.")
    opcoes.add_argument("--commit", required=True, help="commit dos dados, com 40 dígitos")
    opcoes.add_argument("--destino", type=Path, default=RAIZ / ".deposito")
    opcoes.add_argument("--enviar", action="store_true", help="cria o rascunho no Zenodo")
    o = opcoes.parse_args(argumentos)
    try:
        if not COMMIT.fullmatch(o.commit):
            raise Recusa("o commit precisa dos 40 dígitos")
        citacao = le_citacao(CITACAO.read_text(encoding="utf-8"))
        versao = str(citacao["version"])
        ultimo = anterior(json.loads(VERSOES.read_text(encoding="utf-8")), versao)
        dados = metadados(citacao, o.commit, le_notas(NOTAS.read_text(encoding="utf-8")))
        arquivo = monta_arquivo(o.commit, versao, o.destino.resolve())
        print(json.dumps(dados, ensure_ascii=False, indent=2))
        print(f"{arquivo.name}: {arquivo.stat().st_size} bytes")
        if not o.enviar:
            print("Nada foi enviado. Com --enviar, o rascunho é criado no Zenodo.")
            return 0
        chave = os.environ.get("ZENODO_TOKEN", "")
        if not chave:
            raise Recusa("falta ZENODO_TOKEN")
        rascunho = envia(arquivo, dados, ultimo, chave)
    except Recusa as motivo:
        print(f"Rascunho não criado: {motivo}", file=sys.stderr)
        return 1
    print(f"Rascunho {rascunho['id']}, ainda não publicado: {ZENODO}/uploads/{rascunho['id']}")
    print(f"DOI reservado: {rascunho['metadata']['prereserve_doi']['doi']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
