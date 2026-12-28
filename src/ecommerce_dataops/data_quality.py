"""Row-level quality rules and quality metrics for the four-source pipeline."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Mapping, Sequence

import pandas as pd

from .schema_validator import ISSUE_COLUMNS, PRIMARY_KEYS, REQUIRED_COLUMNS

MONEY_FIELDS: dict[str, tuple[str, ...]] = {
    "sales": ("unit_price", "discount_amount", "tax_amount", "shipping_amount"),
    "products": ("unit_cost",),
    "marketing": ("spend_amount", "attributed_revenue"),
}
INTEGER_FIELDS: dict[str, tuple[str, ...]] = {
    "sales": ("quantity",),
    "marketing": ("impressions", "clicks", "conversions"),
}
DATE_FIELDS: dict[str, tuple[str, ...]] = {
    "sales": ("order_date",),
    "customers": ("signup_date",),
    "marketing": ("activity_date",),
}
ORDER_GROUP_FIELDS = ("order_date", "customer_id", "currency_code", "order_status")
ORDER_STATUSES = {"completed", "cancelled", "refunded"}
BOOLEAN_TOKENS = {"true": True, "false": False, "1": True, "0": False, "yes": True, "no": False}
CITY_ALIASES: dict[str, str] = {
    "new york": "New York",
    "new york city": "New York",
    "nyc": "New York",
    "london": "London",
    "london city": "London",
    "toronto": "Toronto",
    "toronto, on": "Toronto",
    "sydney": "Sydney",
    "sydney nsw": "Sydney",
}


@dataclass
class QualityAudit:
    """Findings and disposition state derived from source rows."""

    issues: pd.DataFrame
    rejected_rows: dict[str, set[int]]
    canonical_categories: dict[str, str]
    metrics: pd.DataFrame


def cell(value: object) -> str:
    """Return a safely trimmed text representation; nulls become empty strings."""
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def parse_integer(value: object) -> int | None:
    text = cell(value)
    if not re.fullmatch(r"[+-]?\d+", text):
        return None
    try:
        return int(text)
    except ValueError:
        return None


def parse_money_minor(value: object) -> int | None:
    """Parse a plain decimal amount with at most two fractional digits to cents."""
    text = cell(value)
    if not re.fullmatch(r"[+-]?\d+(?:\.\d{1,2})?", text):
        return None
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None
    if not amount.is_finite():
        return None
    return int((amount * 100).quantize(Decimal("1")))


def _category_key(value: object) -> str:
    return " ".join(cell(value).split()).casefold()


def _build_canonical_categories(products: pd.DataFrame) -> dict[str, str]:
    variants: dict[str, Counter[str]] = defaultdict(Counter)
    for raw_value in products.get("category", pd.Series(dtype="string")):
        trimmed = " ".join(cell(raw_value).split())
        if trimmed:
            variants[trimmed.casefold()][trimmed] += 1
    return {
        key: sorted(counts, key=lambda value: (-counts[value], value))[0]
        for key, counts in variants.items()
    }


def _city_canonical(value: object, known_cities: Mapping[str, str]) -> str | None:
    text = cell(value)
    if not text:
        return None
    alias = CITY_ALIASES.get(text.casefold())
    if alias:
        return alias
    return known_cities.get(text.casefold())


def audit_quality(
    datasets: Mapping[str, pd.DataFrame],
    schema_warnings: Sequence[Mapping[str, object]] = (),
) -> QualityAudit:
    """Run field, key, cross-row, and cross-file quality rules.

    Row numbers are one-based CSV data-row ordinals (the header is excluded).
    Every error retains its source row and rule code. Warnings remain accepted;
    errors with a reject disposition prevent a row from entering clean outputs.
    """
    issues: list[dict[str, object]] = []
    rejected_rows: dict[str, set[int]] = {name: set() for name in REQUIRED_COLUMNS}

    def add_issue(
        dataset: str,
        row_number: int,
        record_key: str,
        field: str,
        rule_code: str,
        severity: str,
        disposition: str,
        raw_value: object,
        message: str,
    ) -> None:
        issues.append(
            {
                "issue_id": "",
                "dataset": dataset,
                "source_row_number": int(row_number),
                "record_key": record_key,
                "field": field,
                "rule_code": rule_code,
                "severity": severity,
                "disposition": disposition,
                "raw_value": cell(raw_value),
                "message": message,
            }
        )
        if disposition in {"reject_row", "reject_order_group", "fail_run"} and row_number > 0:
            rejected_rows[dataset].add(int(row_number))

    # Structural warnings such as extra columns are included in the same issue report.
    for warning in schema_warnings:
        item = {column: warning.get(column, "") for column in ISSUE_COLUMNS}
        item["issue_id"] = ""
        item["source_row_number"] = int(item.get("source_row_number") or 0)
        issues.append(item)

    # Materialize once: per-row Series and repeated full-frame key scans dominate larger imports.
    rows = {name: frame.to_dict(orient="records") for name, frame in datasets.items()}
    # Required values, primary keys, dates, and field-level types.
    for dataset, required_fields in REQUIRED_COLUMNS.items():
        primary_key = PRIMARY_KEYS[dataset]
        counts = Counter(tuple(cell(row.get(field, "")) for field in primary_key) for row in rows[dataset])
        for zero_index, row in enumerate(rows[dataset]):
            row_number = int(zero_index) + 1
            record_key = "|".join(cell(row.get(field, "")) for field in primary_key)

            for field in required_fields:
                if not cell(row.get(field, "")):
                    add_issue(
                        dataset,
                        row_number,
                        record_key,
                        field,
                        "VALUE_REQUIRED",
                        "error",
                        "reject_row",
                        row.get(field, ""),
                        f"Required field {field!r} is blank.",
                    )

            if record_key and any(cell(row.get(field, "")) for field in primary_key):
                key_values = tuple(cell(row.get(field, "")) for field in primary_key)
                if counts[key_values] > 1:
                    add_issue(
                        dataset,
                        row_number,
                        record_key,
                        ",".join(primary_key),
                        "KEY_DUPLICATE",
                        "error",
                        "reject_row",
                        record_key,
                        f"Primary key {key_values!r} occurs more than once; reject every duplicate row.",
                    )

            for field in DATE_FIELDS.get(dataset, ()):
                value = cell(row.get(field, ""))
                if value:
                    try:
                        parsed = date.fromisoformat(value)
                        if parsed.isoformat() != value:
                            raise ValueError("date is not in canonical ISO format")
                    except ValueError:
                        add_issue(
                            dataset,
                            row_number,
                            record_key,
                            field,
                            "VALUE_INVALID_DATE",
                            "error",
                            "reject_row",
                            value,
                            f"{field!r} must be a valid ISO YYYY-MM-DD date.",
                        )

            for field in INTEGER_FIELDS.get(dataset, ()):
                value = cell(row.get(field, ""))
                if not value:
                    continue
                parsed = parse_integer(value)
                if parsed is None:
                    add_issue(
                        dataset,
                        row_number,
                        record_key,
                        field,
                        "VALUE_INVALID_INTEGER",
                        "error",
                        "reject_row",
                        value,
                        f"{field!r} must be a whole number.",
                    )
                elif dataset == "sales" and field == "quantity" and parsed <= 0:
                    add_issue(
                        dataset,
                        row_number,
                        record_key,
                        field,
                        "VALUE_QUANTITY_NONPOSITIVE",
                        "error",
                        "reject_row",
                        value,
                        "Sales quantity must be a positive integer.",
                    )
                elif dataset == "marketing" and parsed < 0:
                    add_issue(
                        dataset,
                        row_number,
                        record_key,
                        field,
                        "VALUE_COUNT_NEGATIVE",
                        "error",
                        "reject_row",
                        value,
                        f"Marketing count {field!r} cannot be negative.",
                    )

            for field in MONEY_FIELDS.get(dataset, ()):
                value = cell(row.get(field, ""))
                if not value:
                    continue
                parsed = parse_money_minor(value)
                if parsed is None or parsed < 0:
                    add_issue(
                        dataset,
                        row_number,
                        record_key,
                        field,
                        "VALUE_INVALID_MONEY",
                        "error",
                        "reject_row",
                        value,
                        f"{field!r} must be a nonnegative decimal amount with at most two fractional digits.",
                    )

            if dataset == "sales":
                status = cell(row.get("order_status", "")).lower()
                if status and status not in ORDER_STATUSES:
                    add_issue(
                        dataset,
                        row_number,
                        record_key,
                        "order_status",
                        "ORDER_STATUS_INVALID",
                        "error",
                        "reject_row",
                        status,
                        f"order_status must be one of {sorted(ORDER_STATUSES)}.",
                    )
                price = parse_money_minor(row.get("unit_price", ""))
                discount = parse_money_minor(row.get("discount_amount", ""))
                quantity = parse_integer(row.get("quantity", ""))
                if price is not None and discount is not None and quantity is not None and quantity > 0:
                    if discount > quantity * price:
                        add_issue(
                            dataset,
                            row_number,
                            record_key,
                            "discount_amount",
                            "DISCOUNT_EXCEEDS_GROSS",
                            "error",
                            "reject_row",
                            row.get("discount_amount", ""),
                            "Line discount cannot exceed quantity multiplied by unit price.",
                        )
            elif dataset == "customers":
                country = cell(row.get("country_code", ""))
                if country and not re.fullmatch(r"[A-Za-z]{2}", country):
                    add_issue(
                        dataset,
                        row_number,
                        record_key,
                        "country_code",
                        "COUNTRY_CODE_INVALID",
                        "error",
                        "reject_row",
                        country,
                        "country_code must contain exactly two ASCII letters.",
                    )
            elif dataset == "products":
                active = cell(row.get("is_active", "")).lower()
                if active and active not in BOOLEAN_TOKENS:
                    add_issue(
                        dataset,
                        row_number,
                        record_key,
                        "is_active",
                        "BOOLEAN_INVALID",
                        "error",
                        "reject_row",
                        active,
                        "is_active must be true/false, 1/0, or yes/no.",
                    )
            elif dataset == "marketing":
                impressions = parse_integer(row.get("impressions", ""))
                clicks = parse_integer(row.get("clicks", ""))
                conversions = parse_integer(row.get("conversions", ""))
                if impressions is not None and clicks is not None and clicks > impressions:
                    add_issue(
                        dataset,
                        row_number,
                        record_key,
                        "clicks",
                        "MARKETING_CLICKS_GT_IMPRESSIONS",
                        "error",
                        "reject_row",
                        row.get("clicks", ""),
                        "Clicks cannot exceed impressions.",
                    )
                if clicks is not None and conversions is not None and conversions > clicks:
                    add_issue(
                        dataset,
                        row_number,
                        record_key,
                        "conversions",
                        "MARKETING_CONVERSIONS_GT_CLICKS",
                        "warning",
                        "warn",
                        row.get("conversions", ""),
                        "Conversions exceed clicks; retained because the source may include view-through attribution.",
                    )

    # Canonicalize categories deterministically and retain a warning for spelling variants.
    canonical_categories = _build_canonical_categories(datasets["products"])
    for zero_index, row in enumerate(rows["products"]):
        raw_category = cell(row.get("category", ""))
        key = _category_key(raw_category)
        canonical = canonical_categories.get(key)
        if raw_category and canonical and " ".join(raw_category.split()) != canonical:
            add_issue(
                "products",
                int(zero_index) + 1,
                cell(row.get("product_id", "")),
                "category",
                "CATEGORY_INCONSISTENT",
                "warning",
                "normalize",
                raw_category,
                f"Category spelling differs from canonical {canonical!r}; normalize case and whitespace.",
            )

    # City alias/casing checks are warnings. The source text is preserved in raw and clean data.
    known_city_spellings: dict[str, str] = {}
    for raw_city in datasets["customers"]["city"]:
        city = cell(raw_city)
        if city:
            known_city_spellings.setdefault(city.casefold(), city)
    for zero_index, row in enumerate(rows["customers"]):
        city = cell(row.get("city", ""))
        canonical = _city_canonical(city, known_city_spellings)
        if city and canonical and city != canonical:
            add_issue(
                "customers",
                int(zero_index) + 1,
                cell(row.get("customer_id", "")),
                "city",
                "CITY_NAME_INCONSISTENT",
                "warning",
                "warn",
                city,
                f"City value is a known alias or casing variant of {canonical!r}; preserve source text until a crosswalk is approved.",
            )

    # Infer the snapshot currency only from syntactically valid codes. Invalid
    # tokens are reported separately and must not cause valid rows to be rejected.
    currency_values: list[tuple[str, str, int, str]] = []
    for dataset in ("sales", "marketing"):
        for zero_index, row in enumerate(rows[dataset]):
            currency = cell(row.get("currency_code", "")).upper()
            if currency and not re.fullmatch(r"[A-Z]{3}", currency):
                key_fields = PRIMARY_KEYS[dataset]
                record_key = "|".join(cell(row.get(field, "")) for field in key_fields)
                add_issue(
                    dataset,
                    int(zero_index) + 1,
                    record_key,
                    "currency_code",
                    "CURRENCY_CODE_INVALID",
                    "error",
                    "reject_row",
                    currency,
                    "currency_code must be a three-letter alphabetic code.",
                )
            elif currency:
                currency_values.append(
                    (currency, dataset, int(zero_index) + 1, cell(row.get("currency_code", "")))
                )
    if currency_values:
        frequencies = Counter(value[0] for value in currency_values)
        run_currency = sorted(frequencies, key=lambda code: (-frequencies[code], code))[0]
        for currency, dataset, row_number, raw_value in currency_values:
            if currency != run_currency:
                row = datasets[dataset].iloc[row_number - 1]
                record_key = "|".join(
                    cell(row.get(field, "")) for field in PRIMARY_KEYS[dataset]
                )
                add_issue(
                    dataset,
                    row_number,
                    record_key,
                    "currency_code",
                    "CURRENCY_MISMATCH",
                    "error",
                    "reject_row",
                    raw_value,
                    f"Currency {currency!r} does not match the snapshot currency {run_currency!r}.",
                )

    # Only accepted dimension keys can satisfy sales foreign keys.
    valid_customer_ids: set[str] = set()
    for zero_index, row in enumerate(rows["customers"]):
        row_number = int(zero_index) + 1
        if row_number not in rejected_rows["customers"]:
            customer_id = cell(row.get("customer_id", ""))
            if customer_id:
                valid_customer_ids.add(customer_id)
    valid_product_ids: set[str] = set()
    for zero_index, row in enumerate(rows["products"]):
        row_number = int(zero_index) + 1
        if row_number not in rejected_rows["products"]:
            product_id = cell(row.get("product_id", ""))
            if product_id:
                valid_product_ids.add(product_id)

    for zero_index, row in enumerate(rows["sales"]):
        row_number = int(zero_index) + 1
        order_line_id = cell(row.get("order_line_id", ""))
        customer_id = cell(row.get("customer_id", ""))
        product_id = cell(row.get("product_id", ""))
        if customer_id and customer_id not in valid_customer_ids:
            add_issue(
                "sales",
                row_number,
                order_line_id,
                "customer_id",
                "FK_CUSTOMER_MISSING",
                "error",
                "reject_row",
                customer_id,
                "Customer identifier does not resolve to an accepted customer in this run.",
            )
        if product_id and product_id not in valid_product_ids:
            add_issue(
                "sales",
                row_number,
                order_line_id,
                "product_id",
                "FK_PRODUCT_MISSING",
                "error",
                "reject_row",
                product_id,
                "Product identifier does not resolve to an accepted product in this run.",
            )

    # Order IDs repeat for legitimate line items. Reject only groups with conflicting attributes.
    orders: dict[str, list[tuple[int, dict]]] = defaultdict(list)
    for zero_index, row in enumerate(rows["sales"]):
        order_id = cell(row.get("order_id", ""))
        if order_id:
            orders[order_id].append((int(zero_index) + 1, row))
    for order_id, members in orders.items():
        if len(members) < 2:
            continue
        values = {
            tuple(
                cell(row.get(field, "")).lower()
                if field == "order_status"
                else cell(row.get(field, "")).upper()
                if field == "currency_code"
                else cell(row.get(field, ""))
                for field in ORDER_GROUP_FIELDS
            )
            for _, row in members
        }
        if len(values) > 1:
            for row_number, row in members:
                add_issue(
                    "sales",
                    row_number,
                    cell(row.get("order_line_id", "")),
                    "order_id",
                    "ORDER_ATTRIBUTE_CONFLICT",
                    "error",
                    "reject_order_group",
                    order_id,
                    f"Order ID {order_id!r} has conflicting date, customer, currency, or status across lines; reject the entire order group.",
                )

    # Assign stable issue IDs after deterministic ordering.
    issues.sort(
        key=lambda item: (
            str(item["dataset"]),
            int(item["source_row_number"]),
            str(item["rule_code"]),
            str(item["field"]),
            str(item["record_key"]),
        )
    )
    for number, issue in enumerate(issues, start=1):
        issue["issue_id"] = f"DQ-{number:06d}"
    issues_frame = pd.DataFrame(issues, columns=ISSUE_COLUMNS)

    metrics_rows: list[dict[str, object]] = []
    for dataset, frame in datasets.items():
        dataset_issues = issues_frame[issues_frame["dataset"].eq(dataset)]
        rejected_count = len(rejected_rows[dataset])
        source_count = len(frame)
        metrics_rows.append(
            {
                "dataset": dataset,
                "source_rows": source_count,
                "accepted_rows": source_count - rejected_count,
                "rejected_rows": rejected_count,
                "warning_count": int(dataset_issues["severity"].eq("warning").sum()),
                "error_count": int(dataset_issues["severity"].eq("error").sum()),
                "issue_count": len(dataset_issues),
                "quality_score_pct": round(
                    100.0 * (source_count - rejected_count) / source_count, 2
                )
                if source_count
                else 0.0,
            }
        )
    metrics = pd.DataFrame(metrics_rows)
    return QualityAudit(
        issues=issues_frame,
        rejected_rows=rejected_rows,
        canonical_categories=canonical_categories,
        metrics=metrics,
    )
