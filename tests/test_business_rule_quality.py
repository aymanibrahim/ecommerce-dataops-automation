from __future__ import annotations

import pandas as pd
import pytest

from ecommerce_dataops.data_quality import audit_quality
from ecommerce_dataops.schema_validator import SchemaValidationError, validate_schemas


def cloned(frames):
    return {name: frame.copy(deep=True) for name, frame in frames.items()}


def test_discount_cannot_exceed_gross_line_amount(valid_raw_frames) -> None:
    raw = cloned(valid_raw_frames)
    raw["sales"].loc[0, "discount_amount"] = "20.51"

    audit = audit_quality(raw, validate_schemas(raw))
    finding = audit.issues[audit.issues["rule_code"].eq("DISCOUNT_EXCEEDS_GROSS")]

    assert len(finding) == 1
    assert finding.iloc[0]["dataset"] == "sales"
    assert int(finding.iloc[0]["source_row_number"]) == 1
    assert 1 in audit.rejected_rows["sales"]


def test_clicks_above_impressions_reject_but_view_through_conversions_warn(valid_raw_frames) -> None:
    raw = cloned(valid_raw_frames)
    raw["marketing"].loc[1, "clicks"] = "1001"
    raw["marketing"].loc[1, "conversions"] = "1002"

    audit = audit_quality(raw, validate_schemas(raw))
    row_findings = audit.issues[
        audit.issues["dataset"].eq("marketing")
        & audit.issues["source_row_number"].eq(2)
    ]

    assert "MARKETING_CLICKS_GT_IMPRESSIONS" in set(row_findings["rule_code"])
    conversion = row_findings[row_findings["rule_code"].eq("MARKETING_CONVERSIONS_GT_CLICKS")]
    assert len(conversion) == 1
    assert conversion.iloc[0]["severity"] == "warning"
    assert conversion.iloc[0]["disposition"] == "warn"
    assert 2 in audit.rejected_rows["marketing"]


def test_invalid_country_boolean_and_duplicate_schema_headers_are_detected(valid_raw_frames) -> None:
    raw = cloned(valid_raw_frames)
    raw["customers"].loc[0, "country_code"] = "USA"
    raw["products"].loc[0, "is_active"] = "sometimes"
    audit = audit_quality(raw, validate_schemas(raw))

    assert {"COUNTRY_CODE_INVALID", "BOOLEAN_INVALID"} <= set(audit.issues["rule_code"])
    assert 1 in audit.rejected_rows["customers"]
    assert 1 in audit.rejected_rows["products"]

    duplicate_columns = cloned(valid_raw_frames)
    sales = duplicate_columns["sales"]
    duplicate_columns["sales"] = pd.concat([sales, sales["order_id"]], axis=1)
    duplicate_columns["sales"].columns = [*sales.columns, "order_id"]
    with pytest.raises(SchemaValidationError, match="duplicate column names"):
        validate_schemas(duplicate_columns)
