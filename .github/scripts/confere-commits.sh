#!/usr/bin/env bash
# Confere o formato das mensagens de um pull request (CONTRIBUTING.md, Commits):
# tipo(escopo): assunto, com inicial minúscula, sem ponto final, sem travessão
# e com até 100 caracteres. Commits de merge e os do Dependabot ficam de fora.
#
#   confere-commits.sh BASE CABECA ["título do pull request"]
#
# O idioma e a atomicidade não dão para conferir aqui: ficam para a revisão.
set -euo pipefail
export LC_ALL=C.UTF-8

FORMATO='^(feat|fix|data|docs|test|refactor|perf|ci|build|chore|revert)(\([a-z0-9-]+\))?!?: [^[:upper:][:space:]]'
falhas=0

confere() { # origem, mensagem
  local motivo=""
  if ! [[ "$2" =~ $FORMATO ]]; then
    motivo="fora do formato tipo(escopo): assunto em minúscula"
  elif [ "${#2}" -gt 100 ]; then
    motivo="tem ${#2} caracteres; o máximo é 100"
  elif [[ "$2" == *. ]]; then
    motivo="termina com ponto"
  elif [[ "$2" == *$'\u2014'* ]]; then
    motivo="usa travessão"
  fi
  [ -n "$motivo" ] || return 0
  echo "$1: $motivo: $2" >&2
  falhas=$((falhas + 1))
}

while IFS=$'\t' read -r hash autor assunto; do
  [ -n "$hash" ] || continue
  [[ "$autor" == *dependabot* ]] || confere "$hash" "$assunto"
done < <(git log --no-merges --format='%h%x09%ae%x09%s' "$1..$2")

[ -z "${3:-}" ] || confere "título" "$3"

if [ "$falhas" -gt 0 ]; then
  echo "$falhas mensagem(ns) fora da regra. Ver CONTRIBUTING.md." >&2
  exit 1
fi
echo "mensagens: ok"
