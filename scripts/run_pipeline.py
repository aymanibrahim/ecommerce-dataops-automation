"""Run the E-Commerce DataOps ETL pipeline from the repository root."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
for path in (PROJECT_ROOT, PROJECT_ROOT / "src"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ecommerce_dataops.pipeline import main


if __name__ == "__main__":
    raise SystemExit(main())
