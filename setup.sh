#!/usr/bin/env bash
# One-time server setup: Python venv + CPU PyTorch + numpy.
# Run from the repo root:  ./setup.sh
set -euo pipefail
cd "$(dirname "$0")"

echo "== SCRAP_ai setup =="

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 not found. On Ubuntu: sudo apt-get install -y python3 python3-pip"
  exit 1
fi

if ! python3 -m venv .venv 2>/dev/null; then
  echo "python3-venv missing — installing via apt (needs sudo)..."
  sudo apt-get update -y
  sudo apt-get install -y python3-venv python3-pip
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q -U pip

echo "installing PyTorch (CPU build — smaller than the default GPU wheel)..."
pip install -q torch --index-url https://download.pytorch.org/whl/cpu \
  || { echo "CPU wheel index failed, falling back to PyPI..."; pip install -q torch; }

pip install -q -r requirements.txt

python - <<'EOF'
import torch, numpy
print(f"OK  torch {torch.__version__} | numpy {numpy.__version__} | "
      f"cpu threads {torch.get_num_threads()}")
EOF

echo
echo "setup complete."
echo "next steps:"
echo "  1. put your text files in data/corpus/"
echo "  2. ./install_auto_update.sh     # optional: auto git pull every 5 min"
echo "  3. ./train.sh                   # prep data + train"
