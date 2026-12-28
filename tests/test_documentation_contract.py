from __future__ import annotations

import re
from pathlib import Path

from ecommerce_dataops.database import SCHEMA

ROOT = Path(__file__).resolve().parents[1]


def test_data_dictionary_names_every_implemented_sqlite_table_and_labels_target_schema() -> None:
    implemented_tables = re.findall(r"CREATE TABLE IF NOT EXISTS\s+(\w+)", SCHEMA)
    dictionary = (ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")

    assert implemented_tables
    assert "## SQLite schema currently implemented" in dictionary
    assert "## Deferred schema components" in dictionary
    assert "typed staging table" in dictionary
    assert all(f"`{table}`" in dictionary for table in implemented_tables)


def test_kpi_documentation_includes_every_marketplace_ratio_shown_by_dashboard() -> None:
    definitions = (ROOT / "docs" / "kpi_definitions.md").read_text(encoding="utf-8")

    assert "Cost per conversion" in definitions
    assert "`Σ(spend) / Σ(conversions)`" in definitions
    assert "half-up rounding" in definitions
    assert "Unavailable when clicks are zero" in definitions


def test_product_requirements_document_marks_upload_and_staging_as_deferred() -> None:
    requirements = (ROOT / "docs" / "project_requirements.md").read_text(
        encoding="utf-8"
    )

    assert "read-only dashboard" in requirements
    assert "FR-01's browser upload slots" in requirements
    assert "FR-03's typed staging table" in requirements
    assert "not delivered features" in requirements
