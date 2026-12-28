"""Benchmark the local pipeline; all generated inputs and outputs are temporary.

Usage: uv run --no-sync --python 3.14.6 python -B scripts/benchmark_pipeline.py \
    --scales 1 10 --repeats 3
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

# Avoid writing import caches in the working tree, even without python -B.
sys.dont_write_bytecode = True
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from ecommerce_dataops.pipeline import run_pipeline
from ecommerce_dataops.schema_validator import DATASET_FILES

ID_FIELDS = {
    "sales": ("order_line_id", "order_id", "customer_id", "product_id"),
    "customers": ("customer_id",),
    "products": ("product_id",),
    "marketing": ("campaign_id",),
}


def prefix_id(value: str, prefix: str) -> str:
    """Namespace a nonblank ID while retaining surrounding whitespace defects."""
    if not value.strip():
        return value
    start = len(value) - len(value.lstrip())
    return value[:start] + prefix + value[start:]


def prefix_claims(value: str, prefix: str) -> str:
    """Rewrite optional JSON order IDs; leave empty/malformed claims untouched."""
    if not value.strip():
        return value
    try:
        claims = json.loads(value)
    except (ValueError, TypeError):
        return value
    if not isinstance(claims, list):
        return value
    changed = False
    for claim in claims:
        if isinstance(claim, dict) and isinstance(claim.get("order_id"), str):
            original = claim["order_id"]
            claim["order_id"] = prefix_id(original, prefix)
            changed |= claim["order_id"] != original
    return json.dumps(claims, ensure_ascii=False, separators=(",", ":")) if changed else value


def scale_fixture(fixture: Path, destination: Path, scale: int) -> dict[str, dict[str, int]]:
    """Repeat rows verbatim except namespaced IDs, preserving within-copy issues."""
    destination.mkdir(parents=True)
    files = {}
    for dataset, filename in DATASET_FILES.items():
        with (fixture / filename).open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = reader.fieldnames
            if not fields or len(fields) != len(set(fields)):
                raise ValueError(f"{filename}: missing or duplicate headers")
            rows = list(reader)
        if not rows or any(None in row or any(v is None for v in row.values()) for row in rows):
            raise ValueError(f"{filename}: empty or structurally malformed fixture")
        path = destination / filename
        written = 0
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            for copy in range(1, scale + 1):
                prefix = f"copy{copy:06d}__"
                for original in rows:
                    row = original.copy()
                    for field in ID_FIELDS[dataset]:
                        if field in row:
                            row[field] = prefix_id(row[field], prefix)
                    if dataset == "marketing" and "order_claims" in row:
                        row["order_claims"] = prefix_claims(row["order_claims"], prefix)
                    writer.writerow(row)
                    written += 1
        files[filename] = {"rows": written, "bytes": path.stat().st_size}
    return files


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path,
                        default=PROJECT_ROOT / "data/synthetic/corrupted_demo",
                        help="Directory containing four synthetic CSVs (never modified)")
    parser.add_argument("--scales", type=positive_int, nargs="+", default=[1, 10, 50])
    parser.add_argument("--repeats", type=positive_int, default=1)
    args = parser.parse_args(argv)
    fixture = args.fixture.expanduser().resolve()
    runs = []
    summaries = []
    with tempfile.TemporaryDirectory(prefix="dataops-benchmark-") as temporary:
        root = Path(temporary)
        for index, scale in enumerate(args.scales):
            raw = root / f"scale-{index}" / "raw"
            files = scale_fixture(fixture, raw, scale)
            elapsed = []
            for repeat in range(1, args.repeats + 1):
                work = root / f"scale-{index}" / f"repeat-{repeat}"
                work.mkdir()
                # Fresh DB, archive, and report paths avoid idempotent rerun shortcuts.
                with contextlib.redirect_stdout(sys.stderr):
                    started = time.perf_counter()
                    result = run_pipeline(
                        raw_dir=raw, output_dir=work / "outputs",
                        db_path=work / "benchmark.sqlite3", archive_dir=work / "archive",
                    )
                    seconds = time.perf_counter() - started
                print(f"scale={scale} repeat={repeat}: {seconds:.3f}s", file=sys.stderr, flush=True)
                elapsed.append(seconds)
                runs.append({
                    "scale": scale, "repeat": repeat, "elapsed_wall_seconds": seconds,
                    "input_files": files,
                    "input_bytes_total": sum(info["bytes"] for info in files.values()),
                    **{key: result[key] for key in (
                        "run_id", "status", "source_rows", "accepted_rows", "rejected_rows",
                        "issue_count", "warning_count", "database_counts", "reconciliation_cents",
                    )},
                })
            summaries.append({
                "scale": scale, "repeats": args.repeats,
                "min_wall_seconds": min(elapsed), "median_wall_seconds": statistics.median(elapsed),
                "max_wall_seconds": max(elapsed),
            })
    print(json.dumps({
        "benchmark": "synthetic_local_pipeline", "python_version": platform.python_version(),
        "platform": platform.platform(), "fixture": fixture.name,
        "timing_scope": "run_pipeline only; includes reads, audit, transforms, archive, SQLite and CSV writes; excludes imports and fixture preparation",
        "storage_policy": "fresh temporary output/database/archive paths per repeat; removed on exit",
        "runs": runs, "summaries": summaries,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
