#!/usr/bin/env bash
# Start the Skill Lineage Explorer (Streamlit UI) on http://localhost:8501.
#
# Usage:  scripts/run_ui.sh [port]
#   port  defaults to 8501 (or $PORT)
#
# Runs from any folder. Installs the app extras into .venv if streamlit is missing.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${1:-${PORT:-8501}}"

if [[ -x "$ROOT/.venv/bin/python" ]]; then
  PY="$ROOT/.venv/bin/python"
else
  echo "No .venv found. Create it first:  python3 -m venv .venv" >&2
  exit 1
fi

if ! "$PY" -c "import streamlit" 2>/dev/null; then
  echo "streamlit not installed; installing app extras..."
  "$PY" -m pip install -e "$ROOT[app]"
fi

if [[ ! -d "$ROOT/src/data/skill_genealogy" ]]; then
  echo "Warning: src/data/skill_genealogy/ not found; the app will ask you to build the tables." >&2
fi

cd "$ROOT/lineage_explorer"
echo "Skill Lineage Explorer -> http://localhost:$PORT"
exec "$PY" -m streamlit run app.py --server.port "$PORT" "${@:2}"
