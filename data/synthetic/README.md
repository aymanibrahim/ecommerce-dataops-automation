# E-Commerce DataOps & AI Automation Platform — Synthetic E-Commerce Datasets

This folder contains reproducible, entirely synthetic fixtures for the E-Commerce DataOps & AI Automation Platform. No real customer, business, or campaign data is used. Python's standard library is sufficient; no external package is required.

## Generate and verify

From the project root, run:

```bash
uv run --python 3.14.6 python scripts/generate_synthetic_data.py
```

The generator uses fixed seed **20261227** by default and writes the same CSV bytes on repeated runs. To reproduce the default exactly, keep the seed unchanged. An alternate seed can be selected with `--seed`; that creates a different but still reproducible fixture. The generator re-reads the files it writes, checks the clean set for zero findings, audits the corrupted set, checks row counts and date coverage, and fails with a nonzero exit code if its expectations are not met.

To use another output directory without changing the project data:

```bash
uv run --python 3.14.6 python scripts/generate_synthetic_data.py --seed 20261227 --output-dir /tmp/ecommerce-dataops-synthetic
```

## Generated files and record counts

| Directory / file | Grain | Rows |
|---|---|---:|
| `clean_reference/sales.csv` | One order line | 1,500 |
| `clean_reference/customers.csv` | One customer | 400 |
| `clean_reference/products.csv` | One product | 60 |
| `clean_reference/marketing.csv` | One campaign per activity date | 180 |
| `corrupted_demo/sales.csv` | One order line | 1,500 |
| `corrupted_demo/customers.csv` | One customer | 400 |
| `corrupted_demo/products.csv` | One product | 60 |
| `corrupted_demo/marketing.csv` | One campaign per activity date | 180 |

The clean and corrupted variants have the same row counts and column order. Corruptions edit field values in the demonstration copies; they never remove rows. Every finding includes the source CSV row number, record key, field, rule code, original value, demonstration value, severity, and expected disposition.

## CSV schema

- `sales.csv`: `order_line_id`, `order_id`, `order_date`, `customer_id`, `product_id`, `quantity`, `unit_price`, `discount_amount`, `tax_amount`, `shipping_amount`, `currency_code`, `order_status`.
- `customers.csv`: `customer_id`, `signup_date`, `country_code`, `city`, `acquisition_channel`.
- `products.csv`: `product_id`, `product_name`, `category`, `unit_cost`, `is_active`.
- `marketing.csv`: `campaign_id`, `activity_date`, `campaign_name`, `channel`, `impressions`, `clicks`, `conversions`, `spend_amount`, `attributed_revenue`, `currency_code`, `order_claims`.

The generator assigns a subset of clean completed orders to same-day synthetic campaigns without replacement. It sets purchase conversions to the number of linked orders and revenue to their summed net amounts. These links are generated before introducing quality problems, not derived during matching. The demonstration therefore includes claims that fail verification when sales lines are rejected. `order_claims` is optional for other exports; see [field mapping](../../docs/source_mapping.md).

All money values are two-decimal USD strings. Dates span January 1 through June 30, 2026; customer signup dates span October through December 2025. IDs are synthetic strings and preserve their prefixes and zero-padding. Sales contain 800 source orders; most have two line items, so multiple rows with the same `order_id` are normal.

## Deliberate corrupted-demo mutations

The generator injects 28 field-level mutations, separated from the clean reference:

| Dataset | Injected issue | Mutation count | Expected treatment |
|---|---|---:|---|
| Sales | Reuse an `order_id` from another source order, creating conflicting order attributes | 1 | Reject every line in the conflicting order group. This is distinct from normal repeated `order_id` values across valid line items. |
| Sales | Blank `customer_id` | 3 | Reject the affected line. |
| Sales | Blank `order_date` | 3 | Reject the affected line. |
| Sales | Negative `quantity` | 3 | Reject the affected line. |
| Sales | Customer ID not present in the customer file | 2 | Reject the affected line as an unknown customer foreign key. |
| Sales | Product ID not present in the product file | 2 | Reject the affected line as an unknown product foreign key. |
| Customers | City aliases and casing variants such as `new york`, `NYC`, `LONDON`, and `Toronto, ON` | 6 | Warn and preserve source text until a crosswalk is approved. |
| Products | Category casing mismatch (`apparel` versus `Apparel`) | 1 | Warn and standardize the case-only variant to the mode spelling. |
| Products | Blank `category` | 4 | Reject the invalid product; sales lines referencing it become explicit downstream foreign-key findings. |
| Marketing | Negative `spend_amount` | 3 | Reject the affected campaign-day row. |

The machine-generated finding count may exceed the 28 direct mutations because the inventory also records all source lines affected by the duplicate-order group and sales lines that reference rejected products. The exact counts and rows for the current seed are in [`data_quality_issues.md`](data_quality_issues.md) and [`corrupted_demo/data_quality_issues.csv`](corrupted_demo/data_quality_issues.csv).

## Which files to use

- Use `clean_reference/` for a valid end-to-end pipeline run, expected-result tests, and a clean dashboard demonstration.
- Use `corrupted_demo/` to demonstrate row-level quality issues and exception reporting. Do not replace it with the clean set when demonstrating rejection handling.
- Treat both directories as raw input fixtures. The generator does not clean, delete, or silently repair any corrupted record.

`generation_manifest.json` records the seed, contract version, date range, actual row counts, detected finding counts, loadable-row estimates, and SHA-256 hashes of generated CSV files. The CSV issue inventory and Markdown summary are regenerated each time.

## Contract note

`city` is included in the customer contract as a required free-text field so the city-name quality example can be represented. Known aliases are warnings in this synthetic inventory, not a universal geocoding rule. Before applying city standardization in a real SME workflow, agree on a canonical crosswalk with the data owner. Product `unit_cost` values are synthetic current-catalog estimates used to calculate estimated COGS and gross profit; they are not historical supplier costs.
