from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from ecommerce_dataops.schema_validator import REQUIRED_COLUMNS


@pytest.fixture
def valid_raw_frames() -> dict[str, pd.DataFrame]:
    """Small, deterministic, all-valid source snapshots for unit/integration tests."""
    records: dict[str, list[dict[str, str]]] = {
        "sales": [
            {
                "order_line_id": "OL-000001",
                "order_id": "ORD-000001",
                "order_date": "2026-01-02",
                "customer_id": "C-000001",
                "product_id": "P-000001",
                "quantity": "2",
                "unit_price": "10.25",
                "discount_amount": "1.00",
                "tax_amount": "1.20",
                "shipping_amount": "0.00",
                "currency_code": "USD",
                "order_status": "completed",
            },
            {
                "order_line_id": "OL-000002",
                "order_id": "ORD-000001",
                "order_date": "2026-01-02",
                "customer_id": "C-000001",
                "product_id": "P-000002",
                "quantity": "1",
                "unit_price": "5.00",
                "discount_amount": "0.00",
                "tax_amount": "0.60",
                "shipping_amount": "0.00",
                "currency_code": "USD",
                "order_status": "completed",
            },
            {
                "order_line_id": "OL-000003",
                "order_id": "ORD-000002",
                "order_date": "2026-01-03",
                "customer_id": "C-000002",
                "product_id": "P-000001",
                "quantity": "1",
                "unit_price": "20.00",
                "discount_amount": "2.00",
                "tax_amount": "1.08",
                "shipping_amount": "5.95",
                "currency_code": "USD",
                "order_status": "cancelled",
            },
        ],
        "customers": [
            {
                "customer_id": "C-000001",
                "signup_date": "2025-12-01",
                "country_code": "US",
                "city": " NYC ",
                "acquisition_channel": "direct",
            },
            {
                "customer_id": "C-000002",
                "signup_date": "2025-12-02",
                "country_code": "GB",
                "city": "London",
                "acquisition_channel": "email",
            },
        ],
        "products": [
            {
                "product_id": "P-000001",
                "product_name": "Widget",
                "category": "Accessories",
                "unit_cost": "6.10",
                "is_active": "true",
            },
            {
                "product_id": "P-000002",
                "product_name": "Gadget",
                "category": "accessories",
                "unit_cost": "2.00",
                "is_active": "yes",
            },
        ],
        "marketing": [
            {
                "campaign_id": "CMP-001",
                "activity_date": "2026-01-02",
                "campaign_name": "Zero activity",
                "channel": "paid_search",
                "impressions": "0",
                "clicks": "0",
                "conversions": "0",
                "spend_amount": "0.00",
                "attributed_revenue": "0.00",
                "currency_code": "USD",
            },
            {
                "campaign_id": "CMP-001",
                "activity_date": "2026-01-03",
                "campaign_name": "Zero activity",
                "channel": "paid_search",
                "impressions": "1000",
                "clicks": "25",
                "conversions": "2",
                "spend_amount": "15.25",
                "attributed_revenue": "40.00",
                "currency_code": "USD",
            },
        ],
    }
    return {
        dataset: pd.DataFrame(rows, columns=REQUIRED_COLUMNS[dataset], dtype="string")
        for dataset, rows in records.items()
    }


@pytest.fixture
def write_raw_inputs(valid_raw_frames):
    """Return a helper that writes source DataFrames to the four contract CSVs."""
    def write(directory: Path, frames: dict[str, pd.DataFrame] | None = None) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        source = frames if frames is not None else valid_raw_frames
        for dataset, frame in source.items():
            frame.to_csv(directory / f"{dataset}.csv", index=False, encoding="utf-8")
        return directory

    return write
