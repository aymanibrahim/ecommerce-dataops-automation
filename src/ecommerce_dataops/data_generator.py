#!/usr/bin/env python
"""Generate reproducible synthetic SME e-commerce CSV fixtures.

The default seed and output directory are fixed so repeated runs produce the
same CSV bytes, quality inventory, and manifest (timestamps are not included).
Only Python's standard library is required.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterable

DEFAULT_SEED = 20261227
CONTRACT_VERSION = "1.3"
SALES_ROWS = 1_500
CUSTOMER_ROWS = 400
PRODUCT_ROWS = 60
MARKETING_ROWS = 180
MAX_DATE = date(2026, 6, 30)
MIN_DATE = date(2026, 1, 1)
CURRENCY = "USD"

CSV_COLUMNS: dict[str, list[str]] = {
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
        "order_claims",
    ],
}

CITY_OPTIONS: dict[str, list[str]] = {
    "US": ["New York", "Austin", "Seattle", "Chicago", "Portland", "Los Angeles"],
    "GB": ["London", "Manchester", "Bristol", "Leeds"],
    "CA": ["Toronto", "Vancouver", "Montreal", "Calgary"],
    "AU": ["Sydney", "Melbourne", "Brisbane", "Perth"],
}
COUNTRY_CODES = list(CITY_OPTIONS)
ACQUISITION_CHANNELS = [
    "organic_search",
    "paid_search",
    "social",
    "email",
    "referral",
    "direct",
]

PRODUCT_CATALOG: dict[str, list[tuple[str, int, int]]] = {
    "Accessories": [
        ("Canvas tote", 900, 2800),
        ("Insulated bottle", 1400, 4200),
        ("Leather card holder", 1800, 6500),
        ("Wool scarf", 2200, 7800),
        ("Travel organizer", 1200, 3600),
        ("Compact umbrella", 1600, 5200),
        ("Everyday belt", 1900, 6900),
        ("Cotton cap", 800, 2400),
        ("Classic sunglasses", 2500, 9500),
        ("Reusable lunch bag", 1100, 3400),
    ],
    "Apparel": [
        ("Essential T-shirt", 1400, 3800),
        ("Relaxed sweatshirt", 3200, 7800),
        ("Everyday hoodie", 3800, 9900),
        ("Linen shirt", 3500, 8900),
        ("Cotton socks", 500, 1800),
        ("Lightweight jacket", 6500, 14500),
        ("Weekend joggers", 3000, 7600),
        ("Ribbed beanie", 1000, 2900),
        ("Classic polo", 2500, 6200),
        ("Packable raincoat", 5200, 12800),
    ],
    "Home": [
        ("Ceramic mug", 900, 2600),
        ("Linen cushion cover", 1600, 4900),
        ("Cotton throw", 3800, 11500),
        ("Glass storage set", 2400, 7200),
        ("Desk organizer", 1700, 5600),
        ("Scented candle", 1200, 3900),
        ("Table runner", 1900, 5400),
        ("Wood serving board", 2600, 8100),
        ("Soft bath towel", 1800, 5900),
        ("Woven basket", 2100, 6800),
    ],
    "Beauty": [
        ("Daily face cleanser", 900, 2900),
        ("Hydrating serum", 1800, 6900),
        ("Mineral sunscreen", 1400, 4200),
        ("Hand cream set", 1100, 3500),
        ("Botanical shampoo", 1200, 3900),
        ("Moisture mask", 1600, 5100),
        ("Body lotion", 1300, 4400),
        ("Gentle toner", 1500, 4700),
        ("Lip balm trio", 700, 2100),
        ("Travel skincare kit", 2200, 7400),
    ],
    "Electronics": [
        ("USB-C cable", 800, 2400),
        ("Wireless mouse", 1800, 5900),
        ("Bluetooth speaker", 3900, 11900),
        ("Desk charging pad", 2500, 7900),
        ("Compact power bank", 2800, 8900),
        ("Webcam cover set", 500, 1600),
        ("Foldable laptop stand", 2300, 7200),
        ("Over-ear headphones", 4900, 15900),
        ("Smart plug", 1500, 4800),
        ("Portable LED lamp", 2700, 8500),
    ],
    "Outdoor": [
        ("Day hike backpack", 4900, 13900),
        ("Camping lantern", 2200, 6900),
        ("Insulated travel cup", 1600, 4800),
        ("Quick-dry towel", 1200, 3600),
        ("Picnic blanket", 2900, 8700),
        ("Trail water flask", 1100, 3400),
        ("Compact first-aid kit", 1300, 4100),
        ("Packable day bag", 2500, 7600),
        ("Outdoor seat pad", 1000, 3100),
        ("Travel cutlery set", 700, 2300),
    ],
}
CAMPAIGNS: list[tuple[str, str]] = [
    ("paid_search", "Brand search"),
    ("paid_search", "Category search"),
    ("paid_social", "New collection social"),
    ("paid_social", "Retargeting social"),
    ("email", "Monthly newsletter"),
    ("display", "Prospecting display"),
    ("affiliate", "Partner referrals"),
    ("paid_search", "Shopping ads"),
    ("paid_social", "Seasonal promotion"),
    ("display", "Product awareness"),
    ("email", "Customer win-back"),
    ("affiliate", "Creator partnership"),
]

# These known aliases are used only to identify the deliberately injected city
# examples in the inventory. They are not an application-wide geocoding service.
CITY_ALIAS_TO_CANONICAL = {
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


def iso_day(value: date) -> str:
    return value.isoformat()


def random_day(rng: random.Random, start: date, end: date) -> date:
    span = (end - start).days
    return start + timedelta(days=rng.randrange(span + 1))


def money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    absolute = abs(cents)
    return f"{sign}{absolute // 100}.{absolute % 100:02d}"


def parse_money_cents(value: str) -> int | None:
    if value is None or not re.fullmatch(r"-?\d+\.\d{2}", str(value)):
        return None
    sign = -1 if value.startswith("-") else 1
    digits = value[1:] if sign < 0 else value
    whole, fractional = digits.split(".", 1)
    return sign * (int(whole) * 100 + int(fractional))


def generate_customers(rng: random.Random) -> list[dict[str, str]]:
    customers: list[dict[str, str]] = []
    pinned_cities = [
        ("US", "New York"),
        ("US", "New York"),
        ("GB", "London"),
        ("GB", "London"),
        ("CA", "Toronto"),
        ("AU", "Sydney"),
    ]
    for index in range(CUSTOMER_ROWS):
        customer_id = f"C-{index + 1:05d}"
        if index < len(pinned_cities):
            country_code, city = pinned_cities[index]
        else:
            country_code = rng.choice(COUNTRY_CODES)
            city = rng.choice(CITY_OPTIONS[country_code])
        customers.append(
            {
                "customer_id": customer_id,
                "signup_date": iso_day(random_day(rng, date(2025, 10, 1), date(2025, 12, 31))),
                "country_code": country_code,
                "city": city,
                "acquisition_channel": rng.choice(ACQUISITION_CHANNELS),
            }
        )
    return customers


def generate_products(rng: random.Random) -> tuple[list[dict[str, str]], dict[str, int]]:
    products: list[dict[str, str]] = []
    prices: dict[str, int] = {}
    categories = list(PRODUCT_CATALOG)
    index = 0
    for category in categories:
        for name, minimum_cents, maximum_cents in PRODUCT_CATALOG[category]:
            index += 1
            product_id = f"P-{index:04d}"
            retail_price_cents = rng.randint(minimum_cents, maximum_cents)
            cost_ratio_percent = rng.randint(35, 65)
            unit_cost_cents = max(1, (retail_price_cents * cost_ratio_percent + 50) // 100)
            products.append(
                {
                    "product_id": product_id,
                    "product_name": name,
                    "category": category,
                    "unit_cost": money(unit_cost_cents),
                    "is_active": "true" if rng.random() < 0.92 else "false",
                }
            )
            prices[product_id] = retail_price_cents
    assert len(products) == PRODUCT_ROWS
    return products, prices


def generate_sales(
    rng: random.Random,
    customers: list[dict[str, str]],
    products: list[dict[str, str]],
    prices: dict[str, int],
) -> list[dict[str, str]]:
    customer_ids = [row["customer_id"] for row in customers]
    product_ids = [row["product_id"] for row in products]
    sales: list[dict[str, str]] = []
    line_number = 0
    double_line_orders = 700
    single_line_orders = 100
    order_count = double_line_orders + single_line_orders

    for order_number in range(1, order_count + 1):
        order_id = f"ORD-{order_number:06d}"
        order_date = random_day(rng, MIN_DATE, MAX_DATE)
        customer_id = rng.choice(customer_ids)
        status = rng.choices(
            ["completed", "cancelled", "refunded"], weights=[0.91, 0.06, 0.03], k=1
        )[0]
        line_count = 2 if order_number <= double_line_orders else 1
        order_lines: list[dict[str, str]] = []
        order_gross = 0

        for _ in range(line_count):
            line_number += 1
            product_id = rng.choice(product_ids)
            quantity = rng.choices([1, 2, 3, 4], weights=[70, 20, 8, 2], k=1)[0]
            unit_price_cents = prices[product_id]
            gross_cents = quantity * unit_price_cents
            discount_percent = rng.choices([0, 5, 10, 15], weights=[58, 20, 17, 5], k=1)[0]
            discount_cents = (gross_cents * discount_percent + 50) // 100
            net_cents = gross_cents - discount_cents
            tax_basis_points = rng.choice([0, 500, 725, 875])
            tax_cents = (net_cents * tax_basis_points + 5_000) // 10_000
            order_gross += gross_cents
            order_lines.append(
                {
                    "order_line_id": f"OL-{line_number:07d}",
                    "order_id": order_id,
                    "order_date": iso_day(order_date),
                    "customer_id": customer_id,
                    "product_id": product_id,
                    "quantity": str(quantity),
                    "unit_price": money(unit_price_cents),
                    "discount_amount": money(discount_cents),
                    "tax_amount": money(tax_cents),
                    "shipping_amount": "0.00",
                    "currency_code": CURRENCY,
                    "order_status": status,
                }
            )
        # Shipping is allocated once at order level, on its first line.
        shipping_cents = 0 if order_gross >= 7_500 else 595
        order_lines[0]["shipping_amount"] = money(shipping_cents)
        sales.extend(order_lines)

    assert len(sales) == SALES_ROWS
    return sales


def generate_marketing(rng: random.Random, sales: list[dict[str, str]]) -> list[dict[str, str]]:
    # Assign synthetic purchase claims BEFORE injecting faults. Never infer a link
    # in the verifier. The same order cannot be allocated twice by this generator.
    revenue = Counter()
    by_day = defaultdict(list)
    for line in sales:
        if line["order_status"] != "completed":
            continue
        key = line["order_id"]
        if key not in revenue:
            by_day[line["order_date"]].append(key)
        revenue[key] += (int(line["quantity"]) * parse_money_cents(line["unit_price"])
                         - parse_money_cents(line["discount_amount"]))
    marketing: list[dict[str, str]] = []
    day_count = (MAX_DATE - MIN_DATE).days + 1
    dates_per_campaign = MARKETING_ROWS // len(CAMPAIGNS)
    assert dates_per_campaign * len(CAMPAIGNS) == MARKETING_ROWS

    for index, (channel, campaign_name) in enumerate(CAMPAIGNS, start=1):
        campaign_id = f"CMP-{index:03d}"
        offsets = sorted(rng.sample(range(day_count), dates_per_campaign))
        for offset in offsets:
            impressions = rng.randint(2_000, 90_000)
            # Keep CTR within roughly 0-7% and click-to-conversion within 0-12%.
            clicks = rng.randint(0, max(1, impressions * 70 // 1_000))
            conversion_limit = rng.randint(0, clicks * 12 // 100)
            spend_cents = rng.randint(2_500, 180_000)
            # Keep the random stream for spend and controlled corruptions stable.
            allocation_draw = rng.randint(3_000, 12_000)
            activity_date = MIN_DATE + timedelta(days=offset)
            pool = by_day[iso_day(activity_date)]
            conversions = min(len(pool), conversion_limit, 1 + allocation_draw % 3)
            keys = [pool.pop() for _ in range(conversions)]
            claims = [{"order_id": key, "amount": money(revenue[key])} for key in keys]
            attributed_cents = sum(revenue[key] for key in keys)
            marketing.append(
                {
                    "campaign_id": campaign_id,
                    "activity_date": iso_day(activity_date),
                    "campaign_name": campaign_name,
                    "channel": channel,
                    "impressions": str(impressions),
                    "clicks": str(clicks),
                    "conversions": str(conversions),
                    "spend_amount": money(spend_cents),
                    "attributed_revenue": money(attributed_cents),
                    "order_claims": json.dumps(claims, separators=(",", ":")),
                    "currency_code": CURRENCY,
                }
            )

    marketing.sort(key=lambda row: (row["campaign_id"], row["activity_date"]))
    assert len(marketing) == MARKETING_ROWS
    return marketing


def mutate_demo(
    rng: random.Random,
    clean: dict[str, list[dict[str, str]]],
) -> tuple[dict[str, list[dict[str, str]]], int]:
    demo = {dataset: [row.copy() for row in rows] for dataset, rows in clean.items()}
    mutation_count = 0

    # Reuse a separate singleton order ID on a line from a different order. The
    # injected collision is guaranteed to disagree on order_date, so the reused
    # ID is detectable as an order-group conflict rather than a legitimate line.
    clean_sales = clean["sales"]
    grouped: dict[str, list[int]] = defaultdict(list)
    for index, row in enumerate(clean_sales):
        grouped[row["order_id"]].append(index)
    target_order_id = "ORD-000001"
    target_indexes = grouped[target_order_id]
    target_date = clean_sales[target_indexes[0]]["order_date"]
    source_index = next(
        index
        for order_id, indexes in grouped.items()
        if len(indexes) == 1
        and order_id != target_order_id
        and clean_sales[indexes[0]]["order_date"] != target_date
    )
    demo["sales"][source_index]["order_id"] = target_order_id
    mutation_count += 1

    singleton_indexes = [
        indexes[0]
        for order_id, indexes in grouped.items()
        if len(indexes) == 1 and order_id != target_order_id and indexes[0] != source_index
    ]
    available = singleton_indexes.copy()
    rng.shuffle(available)

    def take_sales_indexes(count: int) -> list[int]:
        if len(available) < count:
            raise RuntimeError("Not enough isolated singleton sales rows for mutations")
        chosen = available[:count]
        del available[:count]
        return chosen

    for index in take_sales_indexes(3):
        demo["sales"][index]["customer_id"] = ""
        mutation_count += 1
    for index in take_sales_indexes(3):
        demo["sales"][index]["order_date"] = ""
        mutation_count += 1
    for index in take_sales_indexes(3):
        demo["sales"][index]["quantity"] = "-2"
        mutation_count += 1
    for n, index in enumerate(take_sales_indexes(2), start=1):
        demo["sales"][index]["customer_id"] = f"C-UNKNOWN-{n:03d}"
        mutation_count += 1
    for n, index in enumerate(take_sales_indexes(2), start=1):
        demo["sales"][index]["product_id"] = f"P-UNKNOWN-{n:03d}"
        mutation_count += 1

    city_variants = ["new york", "NYC", "LONDON", "London City", "toronto", "Toronto, ON"]
    for index, variant in enumerate(city_variants):
        demo["customers"][index]["city"] = variant
        mutation_count += 1

    category_variant_index = next(
        index
        for index, row in enumerate(demo["products"])
        if row["category"] == "Apparel"
    )
    demo["products"][category_variant_index]["category"] = "apparel"
    mutation_count += 1
    missing_category_pool = [
        index for index in range(len(demo["products"])) if index != category_variant_index
    ]
    product_indexes = rng.sample(missing_category_pool, 4)
    for index in product_indexes:
        demo["products"][index]["category"] = ""
        mutation_count += 1

    marketing_indexes = rng.sample(range(len(demo["marketing"])), 3)
    for index in marketing_indexes:
        spend_cents = parse_money_cents(demo["marketing"][index]["spend_amount"])
        assert spend_cents is not None and spend_cents > 0
        demo["marketing"][index]["spend_amount"] = money(-spend_cents)
        mutation_count += 1

    return demo, mutation_count


def write_csv(path: Path, dataset: str, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS[dataset], extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path, dataset: str) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != CSV_COLUMNS[dataset]:
            raise AssertionError(
                f"Unexpected {dataset} header in {path}: {reader.fieldnames!r}"
            )
        return list(reader)


def city_canonical_form(value: str, canonical_cities: set[str]) -> str | None:
    trimmed = value.strip()
    explicit = CITY_ALIAS_TO_CANONICAL.get(trimmed.casefold())
    if explicit:
        return explicit
    by_casefold = {city.casefold(): city for city in canonical_cities}
    return by_casefold.get(trimmed.casefold())


def finding(
    *,
    dataset: str,
    source_row: int,
    record_key: str,
    field: str,
    rule_code: str,
    severity: str,
    disposition: str,
    source_value: str,
    demo_value: str,
    description: str,
    origin: str = "injected",
) -> dict[str, str]:
    return {
        "issue_id": "",  # Assigned deterministically after sorting.
        "dataset": dataset,
        "source_csv_row": str(source_row),
        "record_key": record_key,
        "field": field,
        "rule_code": rule_code,
        "severity": severity,
        "disposition": disposition,
        "origin": origin,
        "source_value": source_value,
        "demo_value": demo_value,
        "description": description,
    }


def audit_snapshot(
    rows: dict[str, list[dict[str, str]]],
    source_rows: dict[str, list[dict[str, str]]],
) -> list[dict[str, str]]:
    """Apply the documented MVP checks and return row-level findings."""
    findings: list[dict[str, str]] = []
    customers = rows["customers"]
    products = rows["products"]
    sales = rows["sales"]
    marketing = rows["marketing"]
    source_customers = {row["customer_id"]: row for row in source_rows["customers"]}
    source_products = {row["product_id"]: row for row in source_rows["products"]}
    source_sales = {row["order_line_id"]: row for row in source_rows["sales"]}
    source_marketing = {
        (row["campaign_id"], row["activity_date"]): row for row in source_rows["marketing"]
    }

    valid_customer_ids = {
        row["customer_id"]
        for row in customers
        if row["customer_id"].strip()
        and row["signup_date"].strip()
        and re.fullmatch(r"[A-Za-z]{2}", row["country_code"].strip())
        and row["city"].strip()
        and row["acquisition_channel"].strip()
    }
    valid_product_ids = {
        row["product_id"]
        for row in products
        if row["product_id"].strip()
        and row["product_name"].strip()
        and row["category"].strip()
        and parse_money_cents(row["unit_cost"]) is not None
        and parse_money_cents(row["unit_cost"]) >= 0
        and row["is_active"].strip().lower() in {"true", "false", "1", "0", "yes", "no"}
    }

    canonical_cities = {
        row["city"].strip() for row in source_rows["customers"] if row["city"].strip()
    }
    for row_number, row in enumerate(customers, start=1):
        canonical = city_canonical_form(row["city"], canonical_cities)
        if canonical and row["city"].strip() != canonical:
            source = source_customers.get(row["customer_id"], row)
            findings.append(
                finding(
                    dataset="customers",
                    source_row=row_number,
                    record_key=row["customer_id"],
                    field="city",
                    rule_code="CITY_NAME_INCONSISTENT",
                    severity="warning",
                    disposition="warn",
                    source_value=source["city"],
                    demo_value=row["city"],
                    description=(
                        f"City value is a known alias or casing variant of {canonical!r}; "
                        "retain the source text until an approved canonical crosswalk is applied."
                    ),
                )
            )

    category_variants: dict[str, Counter[str]] = defaultdict(Counter)
    for source_row in source_rows["products"]:
        source_category = " ".join(source_row["category"].split())
        if source_category:
            category_variants[source_category.casefold()][source_category] += 1
    canonical_categories = {
        key: sorted(counts, key=lambda value: (-counts[value], value))[0]
        for key, counts in category_variants.items()
    }

    for row_number, row in enumerate(products, start=1):
        source = source_products.get(row["product_id"], row)
        if not row["category"].strip():
            findings.append(
                finding(
                    dataset="products",
                    source_row=row_number,
                    record_key=row["product_id"],
                    field="category",
                    rule_code="VALUE_REQUIRED",
                    severity="error",
                    disposition="reject_row",
                    source_value=source["category"],
                    demo_value=row["category"],
                    description="Required product category is blank; product is not loadable to the clean dimension.",
                )
            )
        else:
            trimmed_category = " ".join(row["category"].split())
            canonical = canonical_categories.get(trimmed_category.casefold())
            if canonical and trimmed_category != canonical:
                findings.append(
                    finding(
                        dataset="products",
                        source_row=row_number,
                        record_key=row["product_id"],
                        field="category",
                        rule_code="CATEGORY_INCONSISTENT",
                        severity="warning",
                        disposition="warn",
                        source_value=source["category"],
                        demo_value=row["category"],
                        description=f"Category spelling differs from the canonical value {canonical!r}; standardize case and whitespace.",
                    )
                )
        unit_cost = parse_money_cents(row["unit_cost"])
        if unit_cost is None or unit_cost < 0:
            findings.append(
                finding(
                    dataset="products",
                    source_row=row_number,
                    record_key=row["product_id"],
                    field="unit_cost",
                    rule_code="VALUE_INVALID_MONEY",
                    severity="error",
                    disposition="reject_row",
                    source_value=source["unit_cost"],
                    demo_value=row["unit_cost"],
                    description="Product unit cost must be a nonnegative amount with two decimal places.",
                )
            )

    sales_by_order: dict[str, list[tuple[int, dict[str, str]]]] = defaultdict(list)
    for row_number, row in enumerate(sales, start=1):
        order_line_id = row["order_line_id"]
        source = source_sales.get(order_line_id, row)
        if not row["customer_id"].strip():
            findings.append(
                finding(
                    dataset="sales",
                    source_row=row_number,
                    record_key=order_line_id,
                    field="customer_id",
                    rule_code="VALUE_REQUIRED",
                    severity="error",
                    disposition="reject_row",
                    source_value=source["customer_id"],
                    demo_value=row["customer_id"],
                    description="Required customer identifier is blank.",
                )
            )
        elif row["customer_id"] not in valid_customer_ids:
            findings.append(
                finding(
                    dataset="sales",
                    source_row=row_number,
                    record_key=order_line_id,
                    field="customer_id",
                    rule_code="FK_CUSTOMER_MISSING",
                    severity="error",
                    disposition="reject_row",
                    source_value=source["customer_id"],
                    demo_value=row["customer_id"],
                    description="Customer identifier does not resolve to an accepted customer in this snapshot.",
                )
            )
        if not row["order_date"].strip():
            findings.append(
                finding(
                    dataset="sales",
                    source_row=row_number,
                    record_key=order_line_id,
                    field="order_date",
                    rule_code="VALUE_REQUIRED",
                    severity="error",
                    disposition="reject_row",
                    source_value=source["order_date"],
                    demo_value=row["order_date"],
                    description="Required order date is blank.",
                )
            )
        try:
            quantity = int(row["quantity"])
        except (TypeError, ValueError):
            quantity = 0
            findings.append(
                finding(
                    dataset="sales",
                    source_row=row_number,
                    record_key=order_line_id,
                    field="quantity",
                    rule_code="VALUE_INVALID_INTEGER",
                    severity="error",
                    disposition="reject_row",
                    source_value=source["quantity"],
                    demo_value=row["quantity"],
                    description="Quantity is not an integer.",
                )
            )
        if quantity <= 0 and row["quantity"].strip() not in {"", "0"}:
            findings.append(
                finding(
                    dataset="sales",
                    source_row=row_number,
                    record_key=order_line_id,
                    field="quantity",
                    rule_code="VALUE_QUANTITY_NONPOSITIVE",
                    severity="error",
                    disposition="reject_row",
                    source_value=source["quantity"],
                    demo_value=row["quantity"],
                    description="Sales quantity must be a positive integer.",
                )
            )
        if not row["product_id"].strip() or row["product_id"] not in valid_product_ids:
            findings.append(
                finding(
                    dataset="sales",
                    source_row=row_number,
                    record_key=order_line_id,
                    field="product_id",
                    rule_code="FK_PRODUCT_MISSING",
                    severity="error",
                    disposition="reject_row",
                    source_value=source["product_id"],
                    demo_value=row["product_id"],
                    description=(
                        "Product identifier does not resolve to an accepted product in this snapshot."
                        if row["product_id"] not in {p["product_id"] for p in products}
                        else "Referenced product is rejected because its required category is blank."
                    ),
                    origin=(
                        "injected"
                        if row["product_id"] != source["product_id"]
                        else "downstream_dimension_rejection"
                    ),
                )
            )
        for field in ("unit_price", "discount_amount", "tax_amount", "shipping_amount"):
            cents = parse_money_cents(row[field])
            if cents is None or cents < 0:
                findings.append(
                    finding(
                        dataset="sales",
                        source_row=row_number,
                        record_key=order_line_id,
                        field=field,
                        rule_code="VALUE_INVALID_MONEY",
                        severity="error",
                        disposition="reject_row",
                        source_value=source[field],
                        demo_value=row[field],
                        description="Sales monetary value must be a nonnegative amount with two decimal places.",
                    )
                )
        if row["order_id"].strip():
            sales_by_order[row["order_id"]].append((row_number, row))

    for order_id, members in sales_by_order.items():
        if len(members) < 2:
            continue
        attributes = {
            (row["order_date"], row["customer_id"], row["currency_code"], row["order_status"])
            for _, row in members
        }
        if len(attributes) > 1:
            for row_number, row in members:
                source = source_sales.get(row["order_line_id"], row)
                findings.append(
                    finding(
                        dataset="sales",
                        source_row=row_number,
                        record_key=row["order_line_id"],
                        field="order_id",
                        rule_code="ORDER_ATTRIBUTE_CONFLICT",
                        severity="error",
                        disposition="reject_order_group",
                        source_value=source["order_id"],
                        demo_value=order_id,
                        description=(
                            f"Reused order identifier {order_id} joins rows with conflicting date, "
                            "customer, currency, or status; reject the full order group."
                        ),
                        origin=(
                            "injected"
                            if source["order_id"] != row["order_id"]
                            else "group_impact"
                        ),
                    )
                )

    for row_number, row in enumerate(marketing, start=1):
        source = source_marketing.get((row["campaign_id"], row["activity_date"]), row)
        spend = parse_money_cents(row["spend_amount"])
        if spend is None or spend < 0:
            findings.append(
                finding(
                    dataset="marketing",
                    source_row=row_number,
                    record_key=f"{row['campaign_id']}|{row['activity_date']}",
                    field="spend_amount",
                    rule_code="VALUE_INVALID_MONEY",
                    severity="error",
                    disposition="reject_row",
                    source_value=source["spend_amount"],
                    demo_value=row["spend_amount"],
                    description="Marketing spend must be nonnegative and use two decimal places.",
                )
            )

    findings.sort(
        key=lambda item: (
            item["dataset"],
            int(item["source_csv_row"]),
            item["rule_code"],
            item["record_key"],
        )
    )
    for sequence, item in enumerate(findings, start=1):
        item["issue_id"] = f"DQ-{sequence:04d}"
    return findings


def write_issue_csv(path: Path, issues: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "issue_id",
        "dataset",
        "source_csv_row",
        "record_key",
        "field",
        "rule_code",
        "severity",
        "disposition",
        "origin",
        "source_value",
        "demo_value",
        "description",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(issues)


def write_issue_markdown(path: Path, issues: list[dict[str, str]], counts: dict[str, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    by_code = Counter(issue["rule_code"] for issue in issues)
    by_dataset = Counter(issue["dataset"] for issue in issues)
    rejected_sales_rows = {
        issue["source_csv_row"]
        for issue in issues
        if issue["dataset"] == "sales"
        and issue["disposition"] in {"reject_row", "reject_order_group"}
    }
    lines = [
        "# Synthetic data quality issues inventory",
        "",
        f"- Generator seed: `{counts['seed']}`",
        f"- Contract version: `{CONTRACT_VERSION}`",
        "- The inventory is generated by `scripts/generate_synthetic_data.py` from the corrupted demo files and the clean-reference lineage.",
        "- Source row numbers start at 1 after the CSV header. No corrupted rows are deleted.",
        f"- Injected field-level mutations: **{counts['injected_mutations']}**.",
        f"- Audited data-quality findings, including group and foreign-key impacts: **{len(issues)}**.",
        f"- Distinct rejected sales source rows: **{len(rejected_sales_rows)} of {counts['sales_rows']}**; accepted sales rows remain above the 1,000-row target.",
        "",
        "## Findings by rule code",
        "",
        "| Rule code | Findings | Dataset(s) |",
        "|---|---:|---|",
    ]
    for code, count in sorted(by_code.items()):
        datasets = ", ".join(
            sorted({issue["dataset"] for issue in issues if issue["rule_code"] == code})
        )
        lines.append(f"| `{code}` | {count} | {datasets} |")
    lines.extend(
        [
            "",
            "## Findings by dataset",
            "",
            "| Dataset | Findings |",
            "|---|---:|",
        ]
    )
    for dataset, count in sorted(by_dataset.items()):
        lines.append(f"| `{dataset}` | {count} |")
    lines.extend(
        [
            "",
            "## Row-level inventory",
            "",
            "The CSV file beside this document contains every finding with its source row, business key, field, source value, corrupted value, disposition, and whether it was directly injected or followed from a rejected dimension/group.",
            "",
            "| Issue ID | Dataset | CSV row | Record key | Field | Rule | Severity | Disposition | Origin |",
            "|---|---|---:|---|---|---|---|---|---|",
        ]
    )
    for issue in issues:
        safe_key = issue["record_key"].replace("|", "\\|")
        lines.append(
            f"| {issue['issue_id']} | {issue['dataset']} | {issue['source_csv_row']} | "
            f"`{safe_key}` | `{issue['field']}` | `{issue['rule_code']}` | "
            f"{issue['severity']} | `{issue['disposition']}` | `{issue['origin']}` |"
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "City alias findings are warnings. Their source text remains unchanged. A future application may normalize them only with an approved crosswalk.",
            "",
            "A reused `order_id` is different from the normal repetition of an order ID across its multiple line items. The intentionally reused ID merges two source orders with conflicting attributes, so all rows in the conflicting order group are flagged.",
            "",
            "Sales lines that point to products with missing required categories are listed as downstream foreign-key findings. This makes the effect of a rejected product dimension explicit rather than silently dropping those lines.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def count_months(rows: Iterable[dict[str, str]], date_field: str) -> int:
    return len({row[date_field][:7] for row in rows if row[date_field]})


def write_manifest(
    path: Path,
    *,
    seed: int,
    root: Path,
    clean_rows: dict[str, list[dict[str, str]]],
    demo_rows: dict[str, list[dict[str, str]]],
    issues: list[dict[str, str]],
    injected_mutations: int,
) -> dict[str, Any]:
    issue_counts = Counter(issue["rule_code"] for issue in issues)
    rejected_sales = {
        issue["source_csv_row"]
        for issue in issues
        if issue["dataset"] == "sales"
        and issue["disposition"] in {"reject_row", "reject_order_group"}
    }
    invalid_products = {
        issue["record_key"]
        for issue in issues
        if issue["dataset"] == "products" and issue["disposition"] == "reject_row"
    }
    valid_marketing = len(demo_rows["marketing"]) - sum(
        1
        for issue in issues
        if issue["dataset"] == "marketing" and issue["disposition"] == "reject_row"
    )
    data_files = sorted(
        path for path in root.rglob("*.csv") if path.is_file()
    )
    file_hashes = {
        str(file_path.relative_to(root)): sha256_file(file_path)
        for file_path in data_files
    }
    manifest: dict[str, Any] = {
        "generator": "scripts/generate_synthetic_data.py",
        "generator_version": "1.1.0",
        "contract_version": CONTRACT_VERSION,
        "seed": seed,
        "date_range": {"start": MIN_DATE.isoformat(), "end": MAX_DATE.isoformat()},
        "currency_code": CURRENCY,
        "row_counts": {
            "clean_reference": {dataset: len(rows) for dataset, rows in clean_rows.items()},
            "corrupted_demo": {dataset: len(rows) for dataset, rows in demo_rows.items()},
        },
        "injected_mutations": injected_mutations,
        "audited_findings": len(issues),
        "audited_findings_by_rule_code": dict(sorted(issue_counts.items())),
        "estimated_clean_loadable_rows_after_documented_rules": {
            "sales": SALES_ROWS - len(rejected_sales),
            "customers": CUSTOMER_ROWS,
            "products": PRODUCT_ROWS - len(invalid_products),
            "marketing": valid_marketing,
        },
        "data_files_sha256": file_hashes,
    }
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def generate(output_dir: Path, seed: int) -> dict[str, Any]:
    rng = random.Random(seed)
    clean: dict[str, list[dict[str, str]]] = {}
    clean["customers"] = generate_customers(rng)
    clean["products"], product_prices = generate_products(rng)
    clean["sales"] = generate_sales(rng, clean["customers"], clean["products"], product_prices)
    clean["marketing"] = generate_marketing(rng, clean["sales"])
    demo, injected_mutations = mutate_demo(rng, clean)

    clean_dir = output_dir / "clean_reference"
    demo_dir = output_dir / "corrupted_demo"
    for dataset in CSV_COLUMNS:
        write_csv(clean_dir / f"{dataset}.csv", dataset, clean[dataset])
        write_csv(demo_dir / f"{dataset}.csv", dataset, demo[dataset])

    # Inspect the files from disk, not only in-memory generation objects.
    clean_readback = {
        dataset: read_csv(clean_dir / f"{dataset}.csv", dataset) for dataset in CSV_COLUMNS
    }
    demo_readback = {
        dataset: read_csv(demo_dir / f"{dataset}.csv", dataset) for dataset in CSV_COLUMNS
    }
    clean_findings = audit_snapshot(clean_readback, clean_readback)
    if clean_findings:
        raise AssertionError(f"Clean reference unexpectedly has issues: {clean_findings[:5]}")
    issues = audit_snapshot(demo_readback, clean_readback)
    if not issues:
        raise AssertionError("Corrupted demo audit produced no findings")

    required_codes = {
        "ORDER_ATTRIBUTE_CONFLICT",
        "VALUE_REQUIRED",
        "VALUE_QUANTITY_NONPOSITIVE",
        "CITY_NAME_INCONSISTENT",
        "CATEGORY_INCONSISTENT",
        "FK_CUSTOMER_MISSING",
        "FK_PRODUCT_MISSING",
        "VALUE_INVALID_MONEY",
    }
    found_codes = {issue["rule_code"] for issue in issues}
    missing_codes = required_codes - found_codes
    if missing_codes:
        raise AssertionError(f"Required corruption not detected: {sorted(missing_codes)}")

    expected_counts = {
        "sales": SALES_ROWS,
        "customers": CUSTOMER_ROWS,
        "products": PRODUCT_ROWS,
        "marketing": MARKETING_ROWS,
    }
    for dataset, minimum in expected_counts.items():
        if len(clean_readback[dataset]) != minimum or len(demo_readback[dataset]) != minimum:
            raise AssertionError(f"Unexpected {dataset} row count; no input rows may be dropped")

    if len({row["order_line_id"] for row in clean_readback["sales"]}) != SALES_ROWS:
        raise AssertionError("Clean reference order_line_id values are not unique")
    if len({row["customer_id"] for row in clean_readback["customers"]}) != CUSTOMER_ROWS:
        raise AssertionError("Clean reference customer_id values are not unique")
    if len({row["product_id"] for row in clean_readback["products"]}) != PRODUCT_ROWS:
        raise AssertionError("Clean reference product_id values are not unique")
    if count_months(clean_readback["sales"], "order_date") < 5:
        raise AssertionError("Sales dates do not cover enough months")
    if count_months(clean_readback["marketing"], "activity_date") < 5:
        raise AssertionError("Marketing dates do not cover enough months")

    rejected_sales_rows = {
        issue["source_csv_row"]
        for issue in issues
        if issue["dataset"] == "sales"
        and issue["disposition"] in {"reject_row", "reject_order_group"}
    }
    valid_sales_count = SALES_ROWS - len(rejected_sales_rows)
    if valid_sales_count < 1_000:
        raise AssertionError(
            f"Only {valid_sales_count} sales lines remain loadable; expected at least 1,000"
        )

    issue_csv = demo_dir / "data_quality_issues.csv"
    issue_md = output_dir / "data_quality_issues.md"
    write_issue_csv(issue_csv, issues)
    summary_counts = {
        "seed": seed,
        "injected_mutations": injected_mutations,
        "sales_rows": SALES_ROWS,
    }
    write_issue_markdown(issue_md, issues, summary_counts)
    manifest = write_manifest(
        output_dir / "generation_manifest.json",
        seed=seed,
        root=output_dir,
        clean_rows=clean_readback,
        demo_rows=demo_readback,
        issues=issues,
        injected_mutations=injected_mutations,
    )
    return {
        "output_dir": output_dir,
        "counts": expected_counts,
        "seed": seed,
        "issues": issues,
        "injected_mutations": injected_mutations,
        "valid_sales_count": valid_sales_count,
        "manifest": manifest,
        "clean_findings": clean_findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Random seed (default: {DEFAULT_SEED})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "data" / "synthetic",
        help="Output directory (default: <project>/data/synthetic)",
    )
    args = parser.parse_args(argv)
    output_dir = args.output_dir.expanduser().resolve()
    try:
        result = generate(output_dir, args.seed)
    except Exception as exc:  # CLI should show a useful failure without a partial success claim.
        print(f"Generation or audit failed: {exc}", file=sys.stderr)
        return 1

    print(f"Synthetic dataset generation: PASS (seed={result['seed']})")
    print(f"Output directory: {result['output_dir']}")
    print("Clean-reference rows:")
    for dataset, count in result["counts"].items():
        print(f"  {dataset}.csv: {count}")
    print("Corrupted-demo rows: same row counts as clean reference; no rows removed")
    print(f"Direct corruption operations: {result['injected_mutations']}")
    print(f"Audited quality findings: {len(result['issues'])}")
    print(f"Loadable sales lines after documented findings: {result['valid_sales_count']}")
    print(f"Inventory: {result['output_dir'] / 'data_quality_issues.md'}")
    print(f"Machine-readable inventory: {result['output_dir'] / 'corrupted_demo' / 'data_quality_issues.csv'}")
    print(f"Manifest: {result['output_dir'] / 'generation_manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
