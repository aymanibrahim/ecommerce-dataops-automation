from __future__ import annotations

from pathlib import Path

import pytest

from ecommerce_dataops import pipeline
from ecommerce_dataops.dashboard_data import load_dashboard_data


def test_dashboard_reads_committed_run_snapshot_when_flat_mirror_fails(
    tmp_path: Path, valid_raw_frames, write_raw_inputs, monkeypatch
) -> None:
    frames = {name: frame.copy(deep=True) for name, frame in valid_raw_frames.items()}
    raw_dir = write_raw_inputs(tmp_path / "raw", frames)
    output_dir = tmp_path / "outputs"
    database_path = tmp_path / "hub.sqlite3"
    archive_dir = tmp_path / "archive"
    first = pipeline.run_pipeline(raw_dir, output_dir, database_path, archive_dir)

    frames["sales"].loc[0, "unit_price"] = "11.25"
    write_raw_inputs(raw_dir, frames)
    original_write_csv = pipeline._write_csv

    def fail_flat_clean_sales(frame, path):
        path = Path(path)
        if path.parent == output_dir.resolve() and path.name == "cleaned_sales.csv":
            raise OSError("injected flat mirror failure")
        return original_write_csv(frame, path)

    monkeypatch.setattr(pipeline, "_write_csv", fail_flat_clean_sales)
    with pytest.raises(OSError, match="injected flat mirror failure"):
        pipeline.run_pipeline(raw_dir, output_dir, database_path, archive_dir)

    current = load_dashboard_data(output_dir, database_path)

    assert current.latest_run is not None
    assert current.latest_run["run_id"] != first["run_id"]
    assert current.sales.loc[0, "net_sales"] == "21.50"
    assert current.sales.loc[0, "unit_price"] == "11.25"
    assert current.sales.loc[0, "net_sales"] != "19.50"
