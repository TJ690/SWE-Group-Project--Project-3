#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$ROOT"

mkdir -p logs
LOG="$ROOT/logs/scan_skill_security_$(date +%Y%m%d_%H%M).log"
echo "log: $LOG"

# Stage 12: security findings and capability inventory of every registry folder
# version and every copy. Needs stages 4a, 4b and 7a of the same mode. Pass
# --force to rebuild, --download-osv-db once to fetch the public OSV database.
nohup "$ROOT/.venv/bin/python" -u -m skill_genealogy.scan_skill_security "$@" > "$LOG" 2>&1 &
PID=$!
nohup caffeinate -i -s -m -w "$PID" > /dev/null 2>&1 &
echo "pid: $PID  follow with: tail -f $LOG"
