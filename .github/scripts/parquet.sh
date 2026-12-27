#!/usr/bin/env bash
# Atualiza os anexos da versão fixa series-parquet, criada no primeiro envio. Gera
# todos os arquivos e envia só os que têm SHA-256 diferente do publicado: um
# envio que falhou é refeito na coleta seguinte. Sem mudança, não envia nada.
#   parquet.sh [pasta]
set -euo pipefail
shopt -s nullglob

versao=series-parquet
pasta="${1:-.bruto/$versao}"

python -m coletor parquet --destino "$pasta"
if ! gh release view "$versao" >/dev/null 2>&1; then
  gh release create "$versao" --latest=false --title "Séries em Parquet, por ano" \
    --notes "Um arquivo por série e ano, com os mesmos valores dos CSV mensais de series/ons/. Os anexos são trocados a cada coleta com dado novo; para uma versão que não muda, use um commit do repositório. A licença, a atribuição e o método estão nos metadados de cada arquivo."
fi
publicados=$(gh api "repos/{owner}/{repo}/releases/tags/$versao" --jq '.assets[] | "\(.digest) \(.name)"')
novos=()
for arquivo in "$pasta"/*.parquet; do
  soma=$(sha256sum "$arquivo" | cut -d' ' -f1)
  grep -qxF "sha256:$soma $(basename "$arquivo")" <<< "$publicados" || novos+=("$arquivo")
done
if [ "${#novos[@]}" -gt 0 ]; then
  gh release upload "$versao" "${novos[@]}" --clobber
fi
echo "${#novos[@]} arquivos enviados"
