#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$ROOT"

mkdir -p logs
LOG="$ROOT/logs/find_copies_signatures_$(date +%Y%m%d_%H%M).log"
echo "log: $LOG"

# Stage 5a: stripped signatures (boilerplate lines removed), then full-body
# signatures. Existing outputs are skipped, so a stopped run resumes at
# the next dataset chunk. Add --force to rebuild everything: it deletes the
# boilerplate list and dataset parts, which dev runs share.
# Runs in the background; caffeinate keeps the Mac awake until the run ends.
nohup bash -ec '
  py="$1"; shift
  "$py" -u -m skill_genealogy.find_copies --only signatures "$@"
  "$py" -u -m skill_genealogy.find_copies --only full-signatures "$@"
' _ "$ROOT/.venv/bin/python" "$@" > "$LOG" 2>&1 &
PID=$!
nohup caffeinate -i -s -m -w "$PID" > /dev/null 2>&1 &
echo "pid: $PID  follow with: tail -f $LOG"
