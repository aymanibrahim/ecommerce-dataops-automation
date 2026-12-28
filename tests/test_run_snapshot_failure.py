from __future__ import annotations

from pathlib import Path

import pytest

from ecommerce_dataops import pipeline
from ecommerce_dataops.dashboard_data import load_dashboard_data
from ecommerce_dataops.database import Database


def test_staging_export_failure_does_not_advance_database_or_dashboard(
    tmp_path: Path, valid_raw_frames, write_raw_inputs, monkeypatch
) -> None:
    frames = {name: frame.copy(deep=True) for name, frame in valid_raw_frames.items()}
    raw_dir = write_raw_inputs(tmp_path / "raw", frames)
    output_dir = tmp_path / "outputs"
    database_path = tmp_path / "hub.sqlite3"
    first = pipeline.run_pipeline(raw_dir, output_dir, database_path, tmp_path / "archive")

    frames["sales"].loc[0, "unit_price"] = "11.25"
    write_raw_inputs(raw_dir, frames)
    original_write_csv = pipeline._write_csv

    def fail_during_staging(frame, path):
        path = Path(path)
        if path.parent.name.startswith(".run_"):
            raise OSError("injected snapshot staging failure")
        return original_write_csv(frame, path)

    monkeypatch.setattr(pipeline, "_write_csv", fail_during_staging)
    with pytest.raises(OSError, match="injected snapshot staging failure"):
        pipeline.run_pipeline(raw_dir, output_dir, database_path, tmp_path / "archive")

    current = load_dashboard_data(output_dir, database_path)
    assert current.latest_run is not None
    assert current.latest_run["run_id"] == first["run_id"]
    assert current.sales.loc[0, "net_sales"] == "19.50"
    with Database(database_path).connect() as connection:
        assert len(connection.execute("SELECT run_id FROM pipeline_runs").fetchall()) == 1
    runs_dir = output_dir / "runs"
    assert not any(path.name.startswith(".run_") for path in runs_dir.iterdir())
