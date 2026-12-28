"""CSV contracts and file-level schema checks for E-Commerce DataOps & AI Automation Platform."""

from __future__ import annotations

from typing import Mapping

import pandas as pd

DATASET_FILES: dict[str, str] = {
    "sales": "sales.csv",
    "customers": "customers.csv",
    "products": "products.csv",
    "marketing": "marketing.csv",
}

REQUIRED_COLUMNS: dict[str, list[str]] = {
    "sales": [
        "order_line_id",
        "order_id",
        "order_date",
        "customer_id",
        "product_id",
        "quantity",
        "unit_price",
        "discount_amount",
        "tax_amount",
        "shipping_amount",
        "currency_code",
        "order_status",
    ],
    "customers": [
        "customer_id",
        "signup_date",
        "country_code",
        "city",
        "acquisition_channel",
    ],
    "products": ["product_id", "product_name", "category", "unit_cost", "is_active"],
    "marketing": [
        "campaign_id",
        "activity_date",
        "campaign_name",
        "channel",
        "impressions",
        "clicks",
        "conversions",
        "spend_amount",
        "attributed_revenue",
        "currency_code",
    ],
}

OPTIONAL_COLUMNS = {"marketing": ["order_claims"]}

PRIMARY_KEYS: dict[str, tuple[str, ...]] = {
    "sales": ("order_line_id",),
    "customers": ("customer_id",),
    "products": ("product_id",),
    "marketing": ("campaign_id", "activity_date"),
}

ISSUE_COLUMNS = [
    "issue_id",
    "dataset",
    "source_row_number",
    "record_key",
    "field",
    "rule_code",
    "severity",
    "disposition",
    "raw_value",
    "message",
]


class SchemaValidationError(ValueError):
    """Raised when an input file cannot satisfy the versioned CSV contract."""


def validate_schemas(datasets: Mapping[str, pd.DataFrame]) -> list[dict[str, object]]:
    """Validate required headers and return non-blocking extra-column warnings.

    Column order is not significant. Missing required columns and repeated column
    names are structural errors because row-level interpretation would be unsafe.
    Extra columns are preserved in staging but ignored by clean transformations.
    """
    missing_datasets = set(DATASET_FILES) - set(datasets)
    if missing_datasets:
        raise SchemaValidationError(
            f"Missing required datasets: {', '.join(sorted(missing_datasets))}"
        )

    warnings: list[dict[str, object]] = []
    for dataset in DATASET_FILES:
        frame = datasets[dataset]
        columns = list(frame.columns)
        duplicated = sorted({str(column) for column in columns if columns.count(column) > 1})
        if duplicated:
            raise SchemaValidationError(
                f"{dataset}.csv has duplicate column names: {', '.join(duplicated)}"
            )
        missing = [column for column in REQUIRED_COLUMNS[dataset] if column not in columns]
        if missing:
            raise SchemaValidationError(
                f"{dataset}.csv is missing required columns: {', '.join(missing)}"
            )
        extra = [str(column) for column in columns if column not in REQUIRED_COLUMNS[dataset]
                 and column not in OPTIONAL_COLUMNS.get(dataset, ())]
        for column in extra:
            warnings.append(
                {
                    "issue_id": "",
                    "dataset": dataset,
                    "source_row_number": 0,
                    "record_key": "",
                    "field": column,
                    "rule_code": "FILE_EXTRA_COLUMN",
                    "severity": "warning",
                    "disposition": "warn",
                    "raw_value": "",
                    "message": f"Extra column {column!r} is retained in raw staging and ignored by the clean model.",
                }
            )
    return warnings
