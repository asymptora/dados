#!/usr/bin/env bash
# Abre, comenta ou fecha as issues automáticas da coleta.
#   avisos.sh abrir  <rótulo> <título> <arquivo com o corpo>
#   avisos.sh fechar <rótulo> <comentário>
# Há no máximo uma issue aberta por rótulo: uma nova falha comenta na issue
# aberta, e a próxima coleta que passa a fecha.
set -euo pipefail

acao="$1"
rotulo="$2"

gh label create "$rotulo" --color d93f0b --description "Aberta e fechada pela automação da coleta" --force >/dev/null

abertas=$(gh issue list --label "$rotulo" --state open --json number --jq '.[].number')

case "$acao" in
  abrir)
    titulo="$3"
    corpo="$4"
    if [ -n "$abertas" ]; then
      for numero in $abertas; do
        gh issue comment "$numero" --body-file "$corpo" >/dev/null
      done
    else
      gh issue create --title "$titulo" --label "$rotulo" --body-file "$corpo" >/dev/null
    fi
    ;;
  fechar)
    comentario="$3"
    for numero in $abertas; do
      gh issue close "$numero" --comment "$comentario" >/dev/null
    done
    ;;
  *)
    echo "ação desconhecida: $acao" >&2
    exit 2
    ;;
esac
