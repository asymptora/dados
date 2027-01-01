"""Monta os arquivos das páginas a partir das séries do repositório.

Um painel que falha não derruba os outros: os que deram certo são gravados, e o
comando termina com erro e diz qual falhou. Falha o que dá erro no cálculo e o que tem
valor impossível (valores.py). O motivo de cada um vai para falhas.tsv, no destino, com
os dias que estão completos e mesmo assim não fecharam. O site abre um aviso com eles.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from indicadores import dia as dia_fechado
from indicadores import distribuicao, hidrologia, leitura, operacao, pagina, preco, recentes, valores

BRASILIA = timezone(timedelta(hours=-3))
PAGINAS: dict[str, Callable[[pagina.Contexto], dict]] = {
    "preco": preco.montar,
    "operacao": operacao.montar,
    "hidrologia": hidrologia.montar,
    "distribuicao": distribuicao.montar,
    "recentes": recentes.montar,
}
FALHAS = "falhas.tsv"


def commit_atual(raiz: Path) -> str:
    return subprocess.run(["git", "-C", str(raiz), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


def montar(destino: Path, raiz: Path = leitura.RAIZ, dia: date | None = None, commit: str | None = None, agora: datetime | None = None, paginas: dict | None = None) -> list[str]:
    """Grava um arquivo por página em `destino` e devolve as que falharam."""
    momento = (agora or datetime.now(BRASILIA)).astimezone(BRASILIA)
    ctx = pagina.contexto(raiz, commit or commit_atual(raiz), momento.isoformat(timespec="seconds"), dia)
    destino.mkdir(parents=True, exist_ok=True)
    falhas, motivos = [], []
    limites = preco.limites_do_pld(raiz)
    for nome, funcao in (PAGINAS if paginas is None else paginas).items():
        try:
            arquivo = funcao(ctx)
            valores.exigir(valores.conferir(arquivo, limites))
            conteudo = pagina.texto(arquivo)
        except Exception as erro:  # uma falha não pode derrubar as outras páginas
            falhas.append(nome)
            motivos += [(nome, a.regra, f"{a.item}: {a.valor}") for a in erro.achados] if isinstance(erro, valores.ForaDaRegra) else [(nome, "erro no cálculo", f"{type(erro).__name__}: {erro}")]
            print(f"{nome}: falhou. {type(erro).__name__}: {erro}", file=sys.stderr)
            continue
        # Troca o arquivo inteiro de uma vez: nunca fica um pela metade.
        parcial = destino / f"{nome}.json.parcial"
        parcial.write_text(conteudo, encoding="utf-8")
        parcial.replace(destino / f"{nome}.json")
        print(f"{nome}: {destino / f'{nome}.json'}")
    if paginas is None:
        print(f"dia: {len(copiar_dias(raiz, destino))} dias fechados")
        if dia is None:
            motivos += dia_fechado.segurados(ctx)
    gravar_motivos(destino / FALHAS, motivos)
    return falhas


def gravar_motivos(arquivo: Path, motivos: list[tuple[str, str, str]]) -> None:
    """Uma linha por motivo. Sem nenhum, só o cabeçalho: quem lê sabe que a conferência rodou."""
    linhas = [("pagina", "regra", "valor"), *motivos]
    arquivo.write_text("".join("\t".join(" ".join(str(c).split()) for c in linha) + "\n" for linha in linhas), encoding="utf-8")


def copiar_dias(raiz: Path, destino: Path) -> list[Path]:
    """Copia os dias fechados, byte a byte. Eles já estão prontos: nada é calculado de novo."""
    dias = sorted((raiz / "dias").glob("*.json"))
    if dias:
        (destino / "dia").mkdir(exist_ok=True)
    return [Path(shutil.copyfile(p, destino / "dia" / p.name)) for p in dias]
