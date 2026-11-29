#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$ROOT"

mkdir -p logs
LOG="$ROOT/logs/summarize_results_dev_$(date +%Y%m%d_%H%M).log"
echo "log: $LOG"

# Stage 11: the RQ1-RQ3 summary CSVs in results/skill_genealogy_dev/.
# Needs stages 7-10 of the same mode. Skips when its tables exist; pass --force
# to rebuild.
"$ROOT/.venv/bin/python" -u -m skill_genealogy.summarize_results --dev "$@" 2>&1 | tee "$LOG"
