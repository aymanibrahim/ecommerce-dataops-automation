from __future__ import annotations

import pandas as pd

from ecommerce_dataops.data_quality import audit_quality
from ecommerce_dataops.schema_validator import validate_schemas


def clone(frames):
    return {name: frame.copy(deep=True) for name, frame in frames.items()}


def test_valid_currency_majority_is_selected_and_other_currency_rows_flagged(valid_raw_frames) -> None:
    raw = clone(valid_raw_frames)
    raw["sales"]["currency_code"] = ["EUR", "EUR", "USD"]
    audit = audit_quality(raw, validate_schemas(raw))

    mismatches = audit.issues[audit.issues["rule_code"].eq("CURRENCY_MISMATCH")]
    assert set(mismatches["dataset"]) == {"sales"}
    assert set(mismatches["source_row_number"]) == {1, 2}
    assert {1, 2}.issubset(audit.rejected_rows["sales"])


def test_equal_valid_currency_frequency_uses_alphabetical_tie_break(valid_raw_frames) -> None:
    raw = clone(valid_raw_frames)
    raw["sales"]["currency_code"] = ["EUR", "EUR", "USD"]
    extra_campaign_day = raw["marketing"].iloc[[1]].copy()
    extra_campaign_day.loc[:, "campaign_id"] = "CMP-002"
    extra_campaign_day.loc[:, "activity_date"] = "2026-01-04"
    raw["marketing"].loc[0, "currency_code"] = "EUR"
    raw["marketing"].loc[1, "currency_code"] = "USD"
    extra_campaign_day.loc[:, "currency_code"] = "USD"
    raw["marketing"] = pd.concat([raw["marketing"], extra_campaign_day], ignore_index=True)

    audit = audit_quality(raw, validate_schemas(raw))

    mismatches = audit.issues[audit.issues["rule_code"].eq("CURRENCY_MISMATCH")]
    assert set(mismatches["dataset"]) == {"sales", "marketing"}
    assert set(mismatches["currency_code"] if "currency_code" in mismatches else mismatches["raw_value"]) == {"USD"}
    assert {3} == set(
        mismatches.loc[mismatches["dataset"].eq("sales"), "source_row_number"]
    )
