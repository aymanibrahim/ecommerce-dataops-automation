from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd
import pytest

from ecommerce_dataops.data_cleaner import clean_datasets
from ecommerce_dataops.data_generator import CSV_COLUMNS
from ecommerce_dataops.data_loader import DataLoadError, load_csv_files
from ecommerce_dataops.data_quality import audit_quality, parse_integer, parse_money_minor
from ecommerce_dataops.schema_validator import (
    DATASET_FILES,
    OPTIONAL_COLUMNS,
    REQUIRED_COLUMNS,
    SchemaValidationError,
    validate_schemas,
)


def clone_frames(frames: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    return {name: frame.copy(deep=True) for name, frame in frames.items()}


def issue_codes(audit, dataset: str | None = None) -> set[str]:
    issues = audit.issues
    if dataset is not None:
        issues = issues[issues["dataset"].eq(dataset)]
    return set(issues["rule_code"])


def test_contract_columns_match_generator_and_dictionary(valid_raw_frames) -> None:
    assert CSV_COLUMNS == {key: cols + OPTIONAL_COLUMNS.get(key, [])
                           for key, cols in REQUIRED_COLUMNS.items()}
    dictionary = (
        Path(__file__).resolve().parents[1] / "docs" / "data_dictionary.md"
    ).read_text(encoding="utf-8")
    for dataset, columns in REQUIRED_COLUMNS.items():
        assert set(valid_raw_frames[dataset].columns) == set(columns)
        for column in CSV_COLUMNS[dataset]:
            assert f"`{column}`" in dictionary


def test_csv_loader_reads_all_required_files_as_strings_and_preserves_leading_zeroes(
    tmp_path: Path, valid_raw_frames, write_raw_inputs
) -> None:
    frames = clone_frames(valid_raw_frames)
    frames["customers"].loc[0, "customer_id"] = "000C001"
    frames["sales"].loc[0, "customer_id"] = "000C001"
    raw_dir = write_raw_inputs(tmp_path / "raw", frames)

    loaded, metadata = load_csv_files(raw_dir)

    assert set(loaded) == set(DATASET_FILES)
    assert loaded["customers"].loc[0, "customer_id"] == "000C001"
    assert all(str(dtype) == "string" for frame in loaded.values() for dtype in frame.dtypes)
    for dataset, frame in loaded.items():
        assert metadata[dataset].row_count == len(frame)
        assert len(metadata[dataset].sha256) == 64
        assert metadata[dataset].byte_size == (raw_dir / DATASET_FILES[dataset]).stat().st_size


def test_loader_rejects_header_only_and_malformed_csv(
    tmp_path: Path, valid_raw_frames, write_raw_inputs
) -> None:
    raw_dir = write_raw_inputs(tmp_path / "header-only")
    sales_header = ",".join(REQUIRED_COLUMNS["sales"])
    (raw_dir / "sales.csv").write_text(sales_header + "\n", encoding="utf-8")
    with pytest.raises(DataLoadError, match="no data rows"):
        load_csv_files(raw_dir)

    malformed_dir = write_raw_inputs(tmp_path / "malformed")
    (malformed_dir / "sales.csv").write_text(
        sales_header + '\n"unterminated value\n', encoding="utf-8"
    )
    with pytest.raises(DataLoadError, match="Cannot parse sales.csv"):
        load_csv_files(malformed_dir)


def test_schema_validation_rejects_missing_columns_and_warns_on_extras(valid_raw_frames) -> None:
    missing = clone_frames(valid_raw_frames)
    missing["marketing"] = missing["marketing"].drop(columns=["campaign_name"])
    with pytest.raises(SchemaValidationError, match="campaign_name"):
        validate_schemas(missing)

    extended = clone_frames(valid_raw_frames)
    extended["sales"]["source_note"] = "retained only in raw input"
    warnings = validate_schemas(extended)
    assert len(warnings) == 1
    assert warnings[0]["rule_code"] == "FILE_EXTRA_COLUMN"
    assert warnings[0]["field"] == "source_note"


def test_duplicate_primary_keys_are_detected_for_sales_and_marketing(valid_raw_frames) -> None:
    raw = clone_frames(valid_raw_frames)
    raw["sales"] = pd.concat([raw["sales"], raw["sales"].iloc[[0]]], ignore_index=True)
    raw["marketing"] = pd.concat(
        [raw["marketing"], raw["marketing"].iloc[[0]]], ignore_index=True
    )

    audit = audit_quality(raw, validate_schemas(raw))
    duplicate_rows = audit.issues[audit.issues["rule_code"].eq("KEY_DUPLICATE")]

    assert set(duplicate_rows.loc[duplicate_rows["dataset"].eq("sales"), "source_row_number"]) == {1, 4}
    assert set(duplicate_rows.loc[duplicate_rows["dataset"].eq("marketing"), "source_row_number"]) == {1, 3}
    assert {1, 4}.issubset(audit.rejected_rows["sales"])
    assert {1, 3}.issubset(audit.rejected_rows["marketing"])


def test_missing_required_values_and_dates_are_recorded(valid_raw_frames) -> None:
    raw = clone_frames(valid_raw_frames)
    raw["sales"].loc[0, "customer_id"] = ""
    raw["sales"].loc[2, "order_date"] = ""
    raw["products"].loc[0, "category"] = " "

    audit = audit_quality(raw, validate_schemas(raw))
    missing = audit.issues[audit.issues["rule_code"].eq("VALUE_REQUIRED")]

    assert {("sales", 1, "customer_id"), ("sales", 3, "order_date"), ("products", 1, "category")} <= {
        (row.dataset, int(row.source_row_number), row.field) for row in missing.itertuples()
    }
    assert {1, 3}.issubset(audit.rejected_rows["sales"])
    assert 1 in audit.rejected_rows["products"]


def test_invalid_numeric_money_and_calendar_date_values_are_rejected(valid_raw_frames) -> None:
    raw = clone_frames(valid_raw_frames)
    raw["sales"].loc[0, "quantity"] = "1.5"
    raw["sales"].loc[0, "unit_price"] = "10.253"
    raw["sales"].loc[2, "order_date"] = "2026-02-30"
    raw["marketing"].loc[0, "impressions"] = "-1"
    raw["marketing"].loc[1, "spend_amount"] = "-0.01"

    audit = audit_quality(raw, validate_schemas(raw))

    assert {
        "VALUE_INVALID_INTEGER",
        "VALUE_INVALID_MONEY",
        "VALUE_INVALID_DATE",
        "VALUE_COUNT_NEGATIVE",
    } <= issue_codes(audit)
    assert {1, 3}.issubset(audit.rejected_rows["sales"])
    assert {1, 2}.issubset(audit.rejected_rows["marketing"])
    assert parse_integer("1.5") is None
    assert parse_integer("-2") == -2
    assert parse_money_minor("10.253") is None
    assert parse_money_minor("10.25") == 1025


def test_unresolved_customer_and_product_keys_are_flagged(valid_raw_frames) -> None:
    raw = clone_frames(valid_raw_frames)
    raw["sales"].loc[0, "customer_id"] = "C-UNKNOWN"
    raw["sales"].loc[2, "product_id"] = "P-UNKNOWN"

    audit = audit_quality(raw, validate_schemas(raw))
    foreign_keys = audit.issues[audit.issues["rule_code"].str.startswith("FK_")]

    assert {"FK_CUSTOMER_MISSING", "FK_PRODUCT_MISSING"} <= set(foreign_keys["rule_code"])
    assert int(foreign_keys["source_row_number"].nunique()) == 2
    assert {1, 3}.issubset(audit.rejected_rows["sales"])


def test_cleaning_normalizes_types_and_categories_without_changing_source(valid_raw_frames) -> None:
    raw = clone_frames(valid_raw_frames)
    original_city = raw["customers"].loc[0, "city"]
    audit = audit_quality(raw, validate_schemas(raw))
    cleaned, rejected = clean_datasets(raw, audit)

    assert rejected.empty
    assert cleaned["sales"]["quantity"].dtype == "int64"
    assert cleaned["sales"].loc[0, "unit_price"].as_tuple().exponent == -2
    assert set(cleaned["products"]["category"]) == {"Accessories"}
    assert cleaned["products"]["is_active"].tolist() == [True, True]
    assert cleaned["customers"].loc[0, "city"] == "NYC"
    assert raw["customers"].loc[0, "city"] == original_city
    assert "CITY_NAME_INCONSISTENT" in issue_codes(audit, "customers")
    assert "CATEGORY_INCONSISTENT" in issue_codes(audit, "products")
