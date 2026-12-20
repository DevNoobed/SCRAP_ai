#!/usr/bin/env bash
# Install a cron job that runs auto_update.sh every 5 minutes, so the
# server always has the latest code from GitHub without you touching it.
# Idempotent: running it again just replaces the existing entry.
set -euo pipefail
REPO_DIR="$(cd "$(dirname "$0")" && pwd)"

LINE="*/5 * * * * $REPO_DIR/auto_update.sh # SCRAP_ai auto-update"

( crontab -l 2>/dev/null | grep -v "# SCRAP_ai auto-update" || true; echo "$LINE" ) \
  | crontab -

echo "installed cron entry:"
crontab -l | grep "# SCRAP_ai auto-update"
echo
echo "the server will now git-pull every 5 minutes."
echo "check progress anytime with:  tail -f $REPO_DIR/logs/auto_update.log"
