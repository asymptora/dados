#!/usr/bin/env bash
# Envia os originais da fonte de .bruto/dados-AAAA-MM/ para a release do mês,
# que é criada no primeiro envio. Um anexo que já está lá não é trocado: o nome
# traz o começo do hash. A licença de cada fonte vai junto, e é regravada para
# acompanhar o texto do repositório. Sem originais novos, não faz nada.
set -euo pipefail
shopt -s nullglob

for pasta in .bruto/dados-*/; do
  tag=$(basename "$pasta")
  arquivos=("$pasta"*)
  [ "${#arquivos[@]}" -gt 0 ] || continue
  if ! gh release view "$tag" >/dev/null 2>&1; then
    gh release create "$tag" --title "Brutos de ${tag#dados-}" \
      --notes "Arquivos da fonte coletados em ${tag#dados-}, guardados quando o SHA-256 mudou. O manifesto de cada conjunto (manifesto/ons/) diz de onde veio cada um; os da CCEE e da ANEEL estão em estado/ccee.json e estado/distribuicao.json. Licença: a de cada fonte, em LICENCAS-DOS-ORIGINAIS.md."
  fi
  existentes=$(gh release view "$tag" --json assets --jq '.assets[].name')
  for arquivo in "${arquivos[@]}"; do
    if ! grep -qxF "$(basename "$arquivo")" <<< "$existentes"; then
      gh release upload "$tag" "$arquivo"
    fi
  done
  gh release upload "$tag" docs/LICENCAS-DOS-ORIGINAIS.md --clobber
done
