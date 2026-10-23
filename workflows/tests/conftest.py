from __future__ import annotations

import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
WORKFLOWS_DIR = TESTS_DIR.parent

for path in (TESTS_DIR, WORKFLOWS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
