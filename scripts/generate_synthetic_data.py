"""Generate the clean and corrupted synthetic CSV fixture sets."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from ecommerce_dataops.data_generator import main


if __name__ == "__main__":
    raise SystemExit(main())
