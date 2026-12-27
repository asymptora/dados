"""O envio dos originais para a release do mês (.github/scripts/brutos.sh), com
um gh simulado que só anota as chamadas."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LICENCAS = "docs/LICENCAS-DOS-ORIGINAIS.md"

GH = """#!/usr/bin/env bash
echo "$*" >> "$CHAMADAS"
case "$1 $2" in
  "release view") [ -f "$EXISTE" ] || exit 1; cat "$EXISTE" ;;
  "release create") : > "$EXISTE" ;;
esac
"""


class Brutos(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        (self.pasta / "gh").write_text(GH, encoding="utf-8")
        (self.pasta / "gh").chmod(0o755)
        (self.pasta / "docs").mkdir()
        (self.pasta / LICENCAS).write_bytes((RAIZ / LICENCAS).read_bytes())

    def enviar(self) -> list[str]:
        ambiente = os.environ | {"PATH": f"{self.pasta}:{os.environ['PATH']}", "CHAMADAS": str(self.pasta / "chamadas"), "EXISTE": str(self.pasta / "existe")}
        subprocess.run([RAIZ / ".github/scripts/brutos.sh"], cwd=self.pasta, env=ambiente, check=True)
        chamadas = self.pasta / "chamadas"
        return [l for l in chamadas.read_text(encoding="utf-8").splitlines() if l.startswith("release upload")] if chamadas.exists() else []

    def original(self, nome: str) -> None:
        destino = self.pasta / ".bruto/dados-2026-12" / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(b"x")

    def test_a_licenca_vai_junto_com_os_originais(self):
        self.original("a.parquet")
        self.assertEqual(self.enviar(), ["release upload dados-2026-12 .bruto/dados-2026-12/a.parquet", f"release upload dados-2026-12 {LICENCAS} --clobber"])

    def test_release_que_ja_existe_tambem_recebe_a_licenca(self):
        (self.pasta / "existe").write_text("a.parquet\n", encoding="utf-8")
        self.original("a.parquet")
        self.original("b.parquet")
        self.assertEqual(self.enviar(), ["release upload dados-2026-12 .bruto/dados-2026-12/b.parquet", f"release upload dados-2026-12 {LICENCAS} --clobber"])

    def test_sem_originais_nao_envia_nada(self):
        self.assertEqual(self.enviar(), [])

    def test_o_texto_traz_a_licenca_de_cada_fonte(self):
        texto = (RAIZ / LICENCAS).read_text(encoding="utf-8")
        for trecho in ("https://opendatacommons.org/licenses/odbl/1-0/", "https://creativecommons.org/licenses/by/4.0/", "ONS", "CCEE", "ANEEL"):
            self.assertIn(trecho, texto)


if __name__ == "__main__":
    unittest.main()
