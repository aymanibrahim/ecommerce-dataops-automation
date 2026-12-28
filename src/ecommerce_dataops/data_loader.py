"""Load the four raw CSV inputs without coercing source values."""

from __future__ import annotations

import csv
import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from .schema_validator import DATASET_FILES


class DataLoadError(RuntimeError):
    """Raised for missing, unreadable, empty, or malformed CSV files."""


@dataclass(frozen=True)
class FileMetadata:
    dataset: str
    file_name: str
    path: str
    sha256: str
    byte_size: int
    row_count: int

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _read_header(path: Path) -> list[str]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            first_row = next(csv.reader(handle), None)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise DataLoadError(f"Cannot read CSV header from {path.name}: {exc}") from exc
    if not first_row:
        raise DataLoadError(f"{path.name} is empty or has no header row.")
    duplicate_headers = sorted({name for name in first_row if first_row.count(name) > 1})
    if duplicate_headers:
        raise DataLoadError(
            f"{path.name} has duplicate header names: {', '.join(duplicate_headers)}"
        )
    return first_row


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_csv_files(raw_dir: str | Path) -> tuple[dict[str, pd.DataFrame], dict[str, FileMetadata]]:
    """Read required CSV files as strings and return frames plus immutable metadata.

    The loader never edits, renames, or rewrites an input file. Empty cells stay
    empty strings so the validation layer, rather than Pandas inference, decides
    how missing values are handled.
    """
    directory = Path(raw_dir).expanduser().resolve()
    if not directory.exists() or not directory.is_dir():
        raise DataLoadError(f"Raw input directory does not exist: {directory}")

    missing = [name for name in DATASET_FILES.values() if not (directory / name).is_file()]
    if missing:
        raise DataLoadError(
            f"Missing required input file(s) in {directory}: {', '.join(missing)}"
        )

    datasets: dict[str, pd.DataFrame] = {}
    metadata: dict[str, FileMetadata] = {}
    for dataset, file_name in DATASET_FILES.items():
        path = directory / file_name
        header = _read_header(path)
        try:
            frame = pd.read_csv(
                path,
                dtype="string",
                keep_default_na=False,
                encoding="utf-8-sig",
                on_bad_lines="error",
            )
        except (OSError, UnicodeDecodeError, pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
            raise DataLoadError(f"Cannot parse {file_name}: {exc}") from exc
        if list(frame.columns) != header:
            raise DataLoadError(f"Header interpretation changed while reading {file_name}.")
        if frame.empty:
            raise DataLoadError(f"{file_name} has a header but no data rows.")
        datasets[dataset] = frame
        metadata[dataset] = FileMetadata(
            dataset=dataset,
            file_name=file_name,
            path=str(path),
            sha256=_sha256(path),
            byte_size=path.stat().st_size,
            row_count=len(frame),
        )
    return datasets, metadata
