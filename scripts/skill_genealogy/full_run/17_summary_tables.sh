#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$ROOT"

mkdir -p logs
LOG="$ROOT/logs/summarize_results_$(date +%Y%m%d_%H%M).log"
echo "log: $LOG"

# Stage 11: the RQ1-RQ3 summary CSVs in results/skill_genealogy/.
# Needs stages 7-10 of the full run. A few minutes, so it runs in the
# foreground. Skips when its tables exist; pass --force to rebuild.
"$ROOT/.venv/bin/python" -u -m skill_genealogy.summarize_results "$@" 2>&1 | tee "$LOG"
