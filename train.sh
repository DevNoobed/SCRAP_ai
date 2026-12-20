#!/usr/bin/env bash
# Prep data (if needed) then train.
#   ./train.sh                      # data/starter (ships with repo) + data/corpus
#   ./train.sh data/mytext          # train ONLY on that path
#   ./train.sh data/starter --steps 5000 --block-size 256
# Tokens are rebuilt automatically whenever any input folder changes.
set -euo pipefail
cd "$(dirname "$0")"

INPUTS=()
if [ $# -gt 0 ] && [[ "$1" != --* ]]; then
  INPUTS=("$1")
  shift
else
  [ -d data/starter ] && INPUTS+=(data/starter)
  [ -d data/corpus ] && INPUTS+=(data/corpus)
fi

if [ ! -f .venv/bin/python ]; then
  echo "no .venv — run ./setup.sh first" >&2
  exit 1
fi
if [ ${#INPUTS[@]} -eq 0 ]; then
  echo "no training data found — put text files in data/corpus/ (see README)" >&2
  exit 1
fi
for inp in "${INPUTS[@]}"; do
  if [ ! -e "$inp" ]; then
    echo "data path '$inp' does not exist" >&2
    exit 1
  fi
done

needs_build=0
if [ ! -f data/tokens/train.bin ]; then
  needs_build=1
else
  for inp in "${INPUTS[@]}"; do
    if [ -d "$inp" ]; then
      if [ -n "$(find "$inp" -newer data/tokens/train.bin -print -quit 2>/dev/null)" ]; then
        needs_build=1
      fi
    elif [ "$inp" -nt data/tokens/train.bin ]; then
      needs_build=1
    fi
  done
fi

if [ "$needs_build" -eq 1 ]; then
  echo "preparing data from: ${INPUTS[*]}"
  .venv/bin/python -m tinygpt.prepare_data --input "${INPUTS[@]}" --out data/tokens
else
  echo "data/tokens up to date (${INPUTS[*]})"
fi

exec .venv/bin/python -m tinygpt.train --data data/tokens --out checkpoints/tiny "$@"
