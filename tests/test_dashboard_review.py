from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_shows_unavailable_for_zero_campaign_denominators(monkeypatch, tmp_path: Path) -> None:
    output_dir = tmp_path / "outputs"
    shutil.copytree(ROOT / "outputs", output_dir)
    marketing_path = output_dir / "cleaned_marketing.csv"
    marketing = pd.read_csv(marketing_path, dtype="string").iloc[[0]].copy()
    marketing.loc[:, "impressions"] = "0"
    marketing.loc[:, "clicks"] = "0"
    marketing.loc[:, "conversions"] = "0"
    marketing.loc[:, "spend_amount"] = "0.00"
    marketing.loc[:, "attributed_revenue"] = "0.00"
    marketing.to_csv(marketing_path, index=False)

    monkeypatch.setenv("DATAOPS_OUTPUT_DIR", str(output_dir))
    monkeypatch.setenv("DATAOPS_DATABASE_PATH", str(tmp_path / "missing.sqlite3"))
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()

    assert not app.exception
    for label in (
        "Click-through rate",
        "Click-to-conversion rate",
        "Cost per click",
        "Cost per conversion",
    ):
        assert next(metric.value for metric in app.metric if metric.label == label) == "Not available"
