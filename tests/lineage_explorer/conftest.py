"""Make the explorer package importable (it lives in lineage_explorer/, not in src/)."""

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2] / "lineage_explorer"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
