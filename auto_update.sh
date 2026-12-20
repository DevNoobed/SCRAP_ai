#!/usr/bin/env bash
# Pull the latest code from GitHub. Called by cron every 5 minutes when
# you run ./install_auto_update.sh. Safe to run manually anytime.
# Logs to logs/auto_update.log; never touches checkpoints/ or data/.
set -uo pipefail
cd "$(dirname "$0")"
mkdir -p logs

STAMP="$(date '+%Y-%m-%d %H:%M:%S')"
if git pull --ff-only --no-edit >> logs/auto_update.log 2>&1; then
  echo "[$STAMP] up to date" >> logs/auto_update.log
else
  echo "[$STAMP] pull FAILED (offline, diverged, or local edits conflict) — see above" \
    >> logs/auto_update.log
fi
