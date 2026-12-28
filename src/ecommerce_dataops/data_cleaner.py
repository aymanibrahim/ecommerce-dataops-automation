"""Normalize accepted source records and preserve a row-level rejection ledger."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Mapping

import pandas as pd

from .data_quality import CITY_ALIASES, QualityAudit, cell, parse_money_minor
from .schema_validator import DATASET_FILES, OPTIONAL_COLUMNS, PRIMARY_KEYS, REQUIRED_COLUMNS

MONEY_FIELDS = {
    "sales": ("unit_price", "discount_amount", "tax_amount", "shipping_amount"),
    "products": ("unit_cost",),
    "marketing": ("spend_amount", "attributed_revenue"),
}
DATE_FIELDS = {
    "sales": ("order_date",),
    "customers": ("signup_date",),
    "marketing": ("activity_date",),
}


def money_decimal(value: object) -> Decimal:
    """Return a two-decimal Decimal for a value already accepted by quality checks."""
    minor = parse_money_minor(value)
    if minor is None:
        raise ValueError(f"Cannot convert invalid money value {value!r}.")
    return (Decimal(minor) / Decimal(100)).quantize(Decimal("0.01"))


def _canonical_city(value: str) -> str:
    """Apply only the small explicit aliases used by the synthetic demo.

    The raw source remains unchanged in staging. Real SME alias mappings should
    be approved and supplied by the data owner before enabling normalization.
    """
    canonical = CITY_ALIASES.get(value.strip().casefold())
    return canonical if canonical else value.strip()


def _clean_date(value: object) -> str:
    parsed = date.fromisoformat(cell(value))
    return parsed.isoformat()


def _canonicalize_categories(
    products: pd.DataFrame, canonical_categories: Mapping[str, str]
) -> pd.DataFrame:
    result = products.copy()
    def normalize(value: object) -> str:
        source = " ".join(cell(value).split())
        if not source:
            return source
        return canonical_categories.get(source.casefold(), source)
    if "category" in result:
        result["category"] = result["category"].map(normalize)
    return result


def clean_datasets(
    raw_datasets: Mapping[str, pd.DataFrame], audit: QualityAudit
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    """Return typed accepted frames and rejected source rows with reason codes.

    Source row numbers are retained in clean frames and in the rejection report.
    Warnings do not reject records. Rejected rows are never dropped without an
    entry in `rejected_records`.
    """
    cleaned: dict[str, pd.DataFrame] = {}
    rejected_records: list[dict[str, object]] = []
    reasons_by_row = {}
    for issue in audit.issues.to_dict(orient="records"):
        if issue["disposition"] in {"reject_row", "reject_order_group", "fail_run"}:
            key = (issue["dataset"], int(issue["source_row_number"]))
            reasons_by_row.setdefault(key, []).append({
                field: str(issue[field]) for field in ("rule_code", "field", "message")
            })

    for dataset in DATASET_FILES:
        raw = raw_datasets[dataset]
        reject_numbers = audit.rejected_rows[dataset]
        for row_number in sorted(reject_numbers):
            row = raw.iloc[row_number - 1]
            record_key = "|".join(cell(row.get(field, "")) for field in PRIMARY_KEYS[dataset])
            reasons = reasons_by_row[dataset, row_number]
            rejected_records.append(
                {
                    "dataset": dataset,
                    "source_row_number": row_number,
                    "record_key": record_key,
                    "rejection_reasons": ";".join(sorted({item["rule_code"] for item in reasons})),
                    "rejection_details_json": json.dumps(reasons, ensure_ascii=False, sort_keys=True),
                    "raw_record_json": json.dumps(
                        {str(key): cell(value) for key, value in row.to_dict().items()},
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                }
            )

        accepted_indexes = [index for index in range(len(raw)) if index + 1 not in reject_numbers]
        frame = raw.iloc[accepted_indexes].copy().reset_index(drop=True)
        frame.insert(0, "source_row_number", [index + 1 for index in accepted_indexes])

        # Trim all text values but do not coerce IDs to numbers.
        for column in frame.columns:
            if column == "source_row_number":
                continue
            frame[column] = frame[column].map(cell)

        for field in DATE_FIELDS.get(dataset, ()):
            frame[field] = frame[field].map(_clean_date)
        for field in MONEY_FIELDS.get(dataset, ()):
            frame[field] = frame[field].map(money_decimal)

        if dataset == "sales":
            frame["quantity"] = frame["quantity"].map(int).astype("int64")
            frame["currency_code"] = frame["currency_code"].str.upper()
            frame["order_status"] = frame["order_status"].str.lower()
        elif dataset == "customers":
            frame["country_code"] = frame["country_code"].str.upper()
            # Keep city aliases visible in this output. Only outer whitespace is removed.
        elif dataset == "products":
            frame["is_active"] = frame["is_active"].str.lower().map(
                {"true": True, "1": True, "yes": True, "false": False, "0": False, "no": False}
            )
            frame = _canonicalize_categories(frame, audit.canonical_categories)
        elif dataset == "marketing":
            for field in ("impressions", "clicks", "conversions"):
                frame[field] = frame[field].map(int).astype("int64")
            frame["currency_code"] = frame["currency_code"].str.upper()

        # Maintain the contract's field order, with source_row_number as lineage.
        expected_order = ["source_row_number", *REQUIRED_COLUMNS[dataset]]
        expected_order.extend(c for c in OPTIONAL_COLUMNS.get(dataset, ()) if c in frame)
        frame = frame[expected_order]
        if dataset == "sales":
            # An accepted subset is insufficient evidence for a whole-order claim.
            rejected_orders = {cell(raw.iloc[i - 1]["order_id"]) for i in reject_numbers}
            frame["order_complete"] = ~frame["order_id"].isin(rejected_orders)
        cleaned[dataset] = frame

    rejected = pd.DataFrame(
        rejected_records,
        columns=[
            "dataset",
            "source_row_number",
            "record_key",
            "rejection_reasons",
            "rejection_details_json",
            "raw_record_json",
        ],
    )
    if not rejected.empty:
        rejected = rejected.sort_values(
            ["dataset", "source_row_number"], kind="stable"
        ).reset_index(drop=True)
    return cleaned, rejected
