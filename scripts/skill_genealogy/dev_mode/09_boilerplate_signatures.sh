#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$ROOT"

mkdir -p logs
LOG="$ROOT/logs/find_copies_signatures_dev_$(date +%Y%m%d_%H%M).log"
echo "log: $LOG"

# Stage 5a: stripped, then full-body signatures. --dev changes only the two
# registry files; the boilerplate lines and both sets of dataset signatures
# are shared with the full run and are built here the first time (about two
# hours), then skipped. No --force, so a dev run never deletes the shared
# files. Runs in the background with caffeinate.
nohup bash -ec '
  "$1" -u -m skill_genealogy.find_copies --dev --only signatures
  "$1" -u -m skill_genealogy.find_copies --dev --only full-signatures
' _ "$ROOT/.venv/bin/python" > "$LOG" 2>&1 &
PID=$!
nohup caffeinate -i -s -m -w "$PID" > /dev/null 2>&1 &
echo "pid: $PID  follow with: tail -f $LOG"
