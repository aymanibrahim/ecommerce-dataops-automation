from __future__ import annotations

import logging
import shutil
from datetime import date
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from ecommerce_dataops.dashboard_data import (
    DashboardDataError,
    OUTPUT_FILES,
    REQUIRED_COLUMNS,
    filter_sales,
    latest_run_metadata,
    load_dashboard_data,
    quality_metrics,
    sum_money_cents,
)
from ecommerce_dataops.pipeline import run_pipeline

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app.py"
OUTPUTS = ROOT / "outputs"
DEMO = ROOT / "data" / "synthetic" / "corrupted_demo"


def test_dashboard_loads_pipeline_outputs_and_run_metadata(tmp_path: Path, monkeypatch) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    for name in ("sales.csv", "customers.csv", "products.csv", "marketing.csv"):
        shutil.copyfile(DEMO / name, raw_dir / name)
    output_dir = tmp_path / "outputs"
    database = tmp_path / "data" / "ecommerce_dataops_automation.sqlite3"
    result = run_pipeline(raw_dir, output_dir, database, tmp_path / "archive")
    data = load_dashboard_data(output_dir, database)
    assert len(data.sales) == 1373
    assert len(data.customers) == 400
    assert len(data.marketing) == 177
    assert data.latest_run is not None
    assert data.latest_run["status"] == "published_with_rejections"
    assert quality_metrics(data.quality)["source_records"] == 2140
    assert data.latest_run["run_id"] == result["run_id"]

    # Metadata selects the snapshot but should not be presented as a sidebar KPI.
    monkeypatch.setenv("DATAOPS_OUTPUT_DIR", str(output_dir))
    monkeypatch.setenv("DATAOPS_DATABASE_PATH", str(database))
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception and not app.sidebar.warning
    assert app.sidebar.date_input and app.sidebar.multiselect
    sidebar = "\n".join(str(getattr(node, "value", "")) for node in app.sidebar)
    for hidden in ("Latest run:", "published_with_rejections", "Run ID:", result["run_id"]):
        assert hidden not in sidebar


def test_exact_money_and_date_channel_filters() -> None:
    assert sum_money_cents(pd.Series(["1.10", "2.20", "-0.30"])) == 300
    sales = pd.DataFrame(
        {
            "order_date": ["2026-01-01", "2026-01-02", "2026-01-03"],
            "acquisition_channel": ["direct", "email", "direct"],
        }
    )
    filtered = filter_sales(sales, date(2026, 1, 2), date(2026, 1, 3), ["direct"])
    assert len(filtered) == 1
    assert filtered.iloc[0]["order_date"] == "2026-01-03"
    assert filter_sales(sales, date(2026, 1, 1), date(2026, 1, 3), []).empty


def test_missing_database_is_nonfatal_when_exports_exist(tmp_path: Path) -> None:
    data = load_dashboard_data(OUTPUTS, tmp_path / "missing.sqlite3")
    assert data.latest_run is None
    assert data.database_warning is None
    metadata, warning = latest_run_metadata(tmp_path / "missing.sqlite3")
    assert metadata is None
    assert warning is None


def test_missing_exports_raise_actionable_error(tmp_path: Path) -> None:
    try:
        load_dashboard_data(tmp_path / "missing-outputs", tmp_path / "missing.sqlite3")
    except DashboardDataError as exc:
        assert "Run `uv run --python 3.14.6 python scripts/run_pipeline.py` first" in str(exc)
    else:
        raise AssertionError("Missing pipeline exports should be reported")


def test_app_has_five_sections_filters_downloads_and_runs_without_database(monkeypatch, tmp_path: Path, caplog) -> None:
    monkeypatch.setenv("DATAOPS_DATABASE_PATH", str(tmp_path / "missing.sqlite3"))
    with caplog.at_level(logging.WARNING, logger="streamlit"):
        app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    assert [element.value for element in app.title] == ["E-Commerce DataOps & AI Automation Platform"]
    assert len(app.tabs) == 5
    assert len(app.metric) >= 15
    assert len(app.get("download_button")) >= 6
    advertising_spend = next(metric.value for metric in app.metric if metric.label == "Advertising expenditure")
    assert advertising_spend == "USD 172,003.82"
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Platform-reported revenue"] == "USD 25,766.92"
    assert metrics["Verified against sales"] == "USD 21,385.96"
    assert metrics["Unverified revenue"] == "USD 4,380.96"
    assert any("marketing_reconciliation.csv" in button.label for button in app.get("download_button"))
    assert not any("The ECharts option already sets aria.label.description" in record.getMessage()
                   for record in caplog.records)
    assert not any("SQLite database not found" in warning.value for warning in app.warning)
    assert any("Showing available CSV exports" in info.value for info in app.sidebar.info)
    assert not any(str(tmp_path) in info.value for info in app.sidebar.info)

    full_sales = next(metric.value for metric in app.metric if metric.label == "Net sales")
    channel_filter = next(widget for widget in app.multiselect if widget.label == "Sales acquisition channels")
    channel_filter.set_value(["direct"]).run()
    filtered_sales = next(metric.value for metric in app.metric if metric.label == "Net sales")
    assert not app.exception
    assert filtered_sales != full_sales
    assert any('data-testid="stMetricValue"' in block.value for block in app.markdown)
    assert next(m.value for m in app.metric if m.label == "Verified against sales") == metrics["Verified against sales"]
    date_filter = next(widget for widget in app.date_input if widget.label == "Order and campaign activity dates")
    date_filter.set_value((date(2026, 1, 1), date(2026, 3, 1))).run()
    date_filtered_sales = next(metric.value for metric in app.metric if metric.label == "Net sales")
    assert not app.exception
    assert date_filtered_sales != filtered_sales
    assert next(m.value for m in app.metric if m.label == "Verified against sales") != metrics["Verified against sales"]


def test_empty_export_frames_render_without_dashboard_exceptions(monkeypatch, tmp_path: Path) -> None:
    output_dir = tmp_path / "empty-outputs"
    output_dir.mkdir()
    for key, filename in OUTPUT_FILES.items():
        pd.DataFrame(columns=sorted(REQUIRED_COLUMNS[key])).to_csv(output_dir / filename, index=False)
    monkeypatch.setenv("DATAOPS_OUTPUT_DIR", str(output_dir))
    monkeypatch.setenv("DATAOPS_DATABASE_PATH", str(tmp_path / "missing.sqlite3"))
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    assert len(app.tabs) == 5
    assert any("No completed sales" in element.value for element in app.info)
