#!/usr/bin/env bash
# Prep data (if needed) then train.
#   ./train.sh                          # uses data/corpus, default settings
#   ./train.sh data/mytext              # custom corpus folder
#   ./train.sh data/corpus --steps 5000 --n-embd 384
# Data is rebuilt automatically when files in the corpus change.
set -euo pipefail
cd "$(dirname "$0")"

CORPUS="data/corpus"
if [ $# -gt 0 ] && [[ "$1" != --* ]]; then
  CORPUS="$1"
  shift
fi

if [ ! -f .venv/bin/python ]; then
  echo "no .venv — run ./setup.sh first" >&2
  exit 1
fi

if [ ! -e "$CORPUS" ]; then
  echo "corpus '$CORPUS' does not exist." >&2
  echo "put your .txt/.md/.jsonl training files there first, e.g.:" >&2
  echo "  mkdir -p $CORPUS && cp /path/to/your/texts/* $CORPUS/" >&2
  exit 1
fi

# build (or rebuild) the tokenized data
if [ ! -f data/tokens/train.bin ] \
   || { [ -d "$CORPUS" ] && [ -n "$(find "$CORPUS" -newer data/tokens/train.bin -print -quit 2>/dev/null)" ]; } \
   || { [ -f "$CORPUS" ] && [ "$CORPUS" -nt data/tokens/train.bin ]; }; then
  echo "preparing data from $CORPUS ..."
  .venv/bin/python -m tinygpt.prepare_data --input "$CORPUS" --out data/tokens
else
  echo "data/tokens up to date (corpus unchanged)"
fi

exec .venv/bin/python -m tinygpt.train --data data/tokens --out checkpoints/tiny "$@"
