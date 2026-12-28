"""Pure ECharts option builders for the Streamlit dashboard."""

from __future__ import annotations

from typing import Any

import pandas as pd


def _labels(frame: pd.DataFrame, column: str) -> list[str]:
    if column not in frame:
        raise ValueError(f"Chart data is missing required column {column!r}.")
    return ["" if pd.isna(value) else str(value) for value in frame[column].tolist()]


def _numbers(frame: pd.DataFrame, column: str) -> list[int | float]:
    if column not in frame:
        raise ValueError(f"Chart data is missing required column {column!r}.")
    values = pd.to_numeric(frame[column], errors="coerce").fillna(0)
    return [float(value) for value in values.tolist()]


def _aria(description: str) -> dict[str, Any]:
    return {"enabled": True, "label": {"description": description}}


def line_option(
    frame: pd.DataFrame,
    *,
    category: str,
    value: str,
    title: str,
    value_label: str,
    description: str,
    zoom: bool = False,
) -> dict[str, Any]:
    labels = _labels(frame, category)
    values = _numbers(frame, value)
    option: dict[str, Any] = {
        "title": {"text": title},
        "tooltip": {"trigger": "axis"},
        "grid": {"left": "5%", "right": "4%", "bottom": "12%", "containLabel": True},
        "xAxis": {
            "type": "category",
            "name": category.replace("_", " ").title(),
            "data": labels,
            "axisLabel": {"hideOverlap": True},
        },
        "yAxis": {"type": "value", "name": value_label},
        "series": [{"name": value_label, "type": "line", "data": values, "symbol": "circle", "symbolSize": 6}],
        "aria": _aria(description),
    }
    if zoom and labels:
        option["dataZoom"] = [{"type": "inside"}, {"type": "slider", "height": 18, "bottom": 4}]
    return option


def bar_option(
    frame: pd.DataFrame,
    *,
    category: str,
    value: str,
    title: str,
    value_label: str,
    description: str,
    horizontal: bool = False,
    zoom: bool = False,
) -> dict[str, Any]:
    labels = _labels(frame, category)
    values = _numbers(frame, value)
    if horizontal:
        x_axis = {"type": "value", "name": value_label}
        y_axis = {"type": "category", "name": category.replace("_", " ").title(), "data": labels, "axisLabel": {"hideOverlap": True}}
    else:
        x_axis = {"type": "category", "name": category.replace("_", " ").title(), "data": labels, "axisLabel": {"hideOverlap": True}}
        y_axis = {"type": "value", "name": value_label}
    option: dict[str, Any] = {
        "title": {"text": title},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "grid": {"left": "5%", "right": "4%", "bottom": "12%", "containLabel": True},
        "xAxis": x_axis,
        "yAxis": y_axis,
        "series": [{"name": value_label, "type": "bar", "data": values, "barMaxWidth": 56}],
        "aria": _aria(description),
    }
    if zoom and labels:
        if horizontal:
            option["dataZoom"] = [{"type": "inside", "yAxisIndex": 0}, {"type": "slider", "yAxisIndex": 0, "width": 16, "right": 2}]
        else:
            option["dataZoom"] = [{"type": "inside", "xAxisIndex": 0}, {"type": "slider", "xAxisIndex": 0, "height": 18, "bottom": 4}]
    return option


def donut_option(
    frame: pd.DataFrame,
    *,
    category: str,
    value: str,
    title: str,
    description: str,
) -> dict[str, Any]:
    labels = _labels(frame, category)
    values = _numbers(frame, value)
    return {
        "title": {"text": title, "left": "center"},
        "tooltip": {"trigger": "item"},
        "legend": {"orient": "horizontal", "left": "center", "bottom": 0},
        "series": [{
            "name": category.replace("_", " ").title(),
            "type": "pie",
            "radius": ["42%", "70%"],
            "center": ["50%", "46%"],
            "avoidLabelOverlap": True,
            "data": [{"name": name, "value": number} for name, number in zip(labels, values)],
            "label": {"show": False},
            "emphasis": {"label": {"show": True, "fontSize": 14, "fontWeight": "bold"}},
        }],
        "aria": _aria(description),
    }
