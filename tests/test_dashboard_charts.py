from __future__ import annotations

import pandas as pd
import pytest

from ecommerce_dataops.dashboard_charts import bar_option, donut_option, line_option


def test_line_option_converts_dates_values_and_adds_zoom_and_accessible_description() -> None:
    frame = pd.DataFrame({"order_date": ["2026-01-01", "2026-01-02"], "net_sales": [12.5, None]})
    option = line_option(
        frame,
        category="order_date",
        value="net_sales",
        title="Revenue",
        value_label="USD net sales",
        description="Daily net sales trend.",
        zoom=True,
    )
    assert option["xAxis"]["data"] == ["2026-01-01", "2026-01-02"]
    assert option["series"][0]["data"] == [12.5, 0.0]
    assert option["dataZoom"][0]["type"] == "inside"
    assert option["aria"]["label"]["description"] == "Daily net sales trend."


def test_vertical_and_horizontal_bar_options_use_correct_category_axes() -> None:
    frame = pd.DataFrame({"name": ["A", "B"], "value": [4, 8]})
    vertical = bar_option(
        frame,
        category="name",
        value="value",
        title="By name",
        value_label="Count",
        description="Counts by name.",
    )
    horizontal = bar_option(
        frame,
        category="name",
        value="value",
        title="By name",
        value_label="Count",
        description="Counts by name.",
        horizontal=True,
        zoom=True,
    )
    assert vertical["xAxis"]["data"] == ["A", "B"]
    assert vertical["yAxis"]["type"] == "value"
    assert horizontal["yAxis"]["data"] == ["A", "B"]
    assert horizontal["xAxis"]["type"] == "value"
    assert horizontal["dataZoom"][1]["yAxisIndex"] == 0


def test_donut_option_serializes_distinct_status_counts() -> None:
    frame = pd.DataFrame({"order_status": ["completed", "cancelled"], "orders": [17, 3]})
    option = donut_option(
        frame,
        category="order_status",
        value="orders",
        title="Order status",
        description="Distinct order counts by status.",
    )
    assert option["series"][0]["type"] == "pie"
    assert option["series"][0]["data"] == [
        {"name": "completed", "value": 17.0},
        {"name": "cancelled", "value": 3.0},
    ]
    assert option["aria"]["label"]["description"] == "Distinct order counts by status."


def test_chart_option_builder_reports_missing_data_columns() -> None:
    with pytest.raises(ValueError, match="missing required column"):
        line_option(
            pd.DataFrame({"order_date": ["2026-01-01"]}),
            category="order_date",
            value="net_sales",
            title="Revenue",
            value_label="USD net sales",
            description="Daily net sales.",
        )
