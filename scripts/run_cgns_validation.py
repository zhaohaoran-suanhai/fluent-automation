from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

main = importlib.import_module("examples.steadytest_001.steadytest_001").main

if __name__ == "__main__":
    raise SystemExit(main())
