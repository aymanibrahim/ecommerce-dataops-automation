# Data dictionary

**Input contract:** version 1.3 (`scripts/generate_synthetic_data.py`). All fixtures and published examples in this repository are synthetic. Column names are exact and case-sensitive; input column order is not significant. All CSV values are read as strings first so identifiers retain leading zeroes.

## Shared conventions

- The four files are complete snapshots for one run and must be named `sales.csv`, `customers.csv`, `products.csv`, and `marketing.csv`.
- Data-row numbers start at 1 after the header. Clean and rejected outputs retain `source_row_number` for lineage.
- Empty strings are considered missing after trimming. Identifiers and labels remain strings; surrounding whitespace is trimmed during cleaning.
- Input dates use exact ISO calendar form `YYYY-MM-DD`.
- Money must be a plain nonnegative decimal with no more than two fractional digits, no currency symbol, and no thousands separators. SQLite stores accepted money as integer minor units. A sales/marketing run uses the most frequent valid three-letter currency token; ties are resolved alphabetically. This is a documented demo policy, not an SME-approved currency configuration.
- Sales `order_id` repeats legitimately across order lines. Sales row uniqueness is determined by `order_line_id`; a group is rejected if its order-level attributes conflict.

## Input file contracts

### `sales.csv` — one row per order line

| Column | Contract and meaning | Key / relationship |
|---|---|---|
| `order_line_id` | Required string; unique natural key for a line | Primary key within a run |
| `order_id` | Required string; shared by lines in one order | Repeats normally; order-level attributes must agree |
| `order_date` | Required ISO date | Order date |
| `customer_id` | Required string | Foreign key to an accepted `customers.customer_id` in the same run |
| `product_id` | Required string | Foreign key to an accepted `products.product_id` in the same run |
| `quantity` | Required positive whole number | Units on the line |
| `unit_price` | Required nonnegative two-decimal amount | Transaction unit price |
| `discount_amount` | Required nonnegative two-decimal amount; no more than quantity × unit price | Line-level discount |
| `tax_amount` | Required nonnegative two-decimal amount | Line-allocated tax, excluded from merchandise revenue |
| `shipping_amount` | Required nonnegative two-decimal amount | Line-allocated shipping, excluded from merchandise revenue |
| `currency_code` | Required three-letter alphabetic token; case normalized | Must match the inferred run currency |
| `order_status` | `completed`, `cancelled`, or `refunded`; case normalized | All lines for an order must agree |

### `customers.csv` — one row per customer

| Column | Contract and meaning | Key / relationship |
|---|---|---|
| `customer_id` | Required string, unique | Primary key; referenced by sales |
| `signup_date` | Required ISO date | Customer attribute |
| `country_code` | Required, exactly two ASCII letters; uppercased | Syntax is checked; no live country registry lookup is performed |
| `city` | Required free-text string | Known aliases/case variants may be warned; source text is preserved |
| `acquisition_channel` | Required nonblank string | Sales dimension used by the dashboard filter |

No customer name, email, phone, address, payment, or other direct identifier is part of this contract.

### `products.csv` — one row per product

| Column | Contract and meaning | Key / relationship |
|---|---|---|
| `product_id` | Required string, unique | Primary key; referenced by sales |
| `product_name` | Required nonblank string | Product label |
| `category` | Required nonblank string | Case/whitespace variants may be normalized to the deterministic most frequent spelling |
| `unit_cost` | Required nonnegative two-decimal amount | Current catalog snapshot estimate, not historical supplier cost |
| `is_active` | Required boolean token: `true`/`false`, `1`/`0`, or `yes`/`no` (case-insensitive) | Stored in SQLite as 1/0 |

### `marketing.csv` — one row per campaign per activity date

| Column | Contract and meaning | Key / relationship |
|---|---|---|
| `campaign_id` | Required string | First part of composite key |
| `activity_date` | Required ISO date | Second part of composite key |
| `campaign_name` | Required nonblank string | Campaign label |
| `channel` | Required nonblank string | Marketing-source channel; not the sales acquisition-channel filter |
| `impressions` | Required nonnegative whole number | Source-reported count |
| `clicks` | Required nonnegative whole number, no greater than impressions | Source-reported count |
| `conversions` | Required nonnegative whole number | Values above clicks are warned, not rejected |
| `spend_amount` | Required nonnegative two-decimal amount | Campaign cost |
| `attributed_revenue` | Required nonnegative two-decimal amount | Reported total, preserved and split by the verifier |
| `order_claims` | Optional JSON array of order/amount pairs | Same-run `sales.order_id`; see [field mapping](source_mapping.md) |
| `currency_code` | Required three-letter alphabetic token; case normalized | Must match the inferred run currency |

The natural primary key is (`campaign_id`, `activity_date`). Duplicate campaign-day rows are rejected as ambiguous; they are not silently summed. Each claim links one campaign day to a whole order. The optional evidence stays in `raw_records` and the input archive; the claim ledger and day-level results are stored as `analytics_results` JSON, not as additional columns in `clean_marketing`.

## SQLite schema currently implemented

All keys are scoped by `run_id` so rows from different full snapshots do not mix.

| Table | Key / grain | Stored data and constraints |
|---|---|---|
| `pipeline_runs` | `run_id`; `input_hash` is unique | Status, started/completed UTC timestamps, and aggregate source/accepted/rejected row counts |
| `source_files` | (`run_id`, `dataset`) | File name, source path, SHA-256, byte size, row count; foreign key to the run |
| `raw_records` | (`run_id`, `dataset`, `source_row_number`) | Parsed source-row JSON; foreign key to matching source-file metadata. Exact source bytes are archived separately. |
| `clean_customers` | (`run_id`, `customer_id`) | Accepted customer attributes and source row |
| `clean_products` | (`run_id`, `product_id`) | Accepted product attributes, integer `unit_cost_minor`, Boolean 0/1, source row |
| `clean_sales` | (`run_id`, `order_line_id`) | Accepted sales fields, integer minor units, positive quantity, and same-run customer/product foreign keys |
| `clean_marketing` | (`run_id`, `campaign_id`, `activity_date`) | Accepted campaign-day metrics and integer minor-unit amounts with nonnegative checks |
| `rejected_records` | (`run_id`, `dataset`, `source_row_number`) | Record key, rejection reason codes, detailed issue JSON, and raw-record JSON |
| `analytics_results` | (`run_id`, `report_name`, `record_key`) | JSON payloads of generated analytical report records |

The latest run is selected by descending `completed_at` and `run_id`; a separate active-run pointer does not exist. Quality findings are emitted in `quality_report.csv`, not in a dedicated SQLite issue table.

## Pipeline report files

The pipeline writes a complete set under `outputs/runs/<run_id>/` and updates flat compatibility copies under `outputs/`:

| File | Grain / content |
|---|---|
| `quality_report.csv` | Dataset summary rows (`record_type=dataset_summary`) plus issue-detail rows (`record_type=issue_detail`). Issue fields include `issue_id`, `dataset`, `source_row_number`, `record_key`, `field`, `rule_code`, `severity`, `disposition`, `raw_value`, and `message`. |
| `rejected_records.csv` | One rejected source row; `dataset`, `source_row_number`, `record_key`, `rejection_reasons`, `rejection_details_json`, `raw_record_json`. |
| `cleaned_sales.csv` | One accepted order line for every accepted status; source fields plus `source_row_number`, `order_complete` (no rejected sibling line), same-run product name/category/cost, customer acquisition channel, and derived `gross_sales`, `discounts`, `net_sales`, `estimated_cogs`, `estimated_gross_profit`, `tax_collected`, and `shipping_charged`. |
| `cleaned_customers.csv` | One accepted customer; source fields plus `source_row_number`. City aliases remain visible. |
| `cleaned_products.csv` | One accepted product; source fields plus `source_row_number`; category variants are standardized. |
| `cleaned_marketing.csv` | One accepted campaign-day row; required fields, `source_row_number`, `verified_orders`, `verified_revenue`, and `unverified_revenue`. |
| `marketing_reconciliation.csv` | One claim or one day-level exception/zero row, with source row, campaign ID, date, currency, order ID, reported amount, accepted order net if found, verified and unverified amounts, and `reason`. |
| `daily_sales.csv` | Completed-order aggregates by `order_date`. |
| `product_performance.csv` | Completed-order aggregates by product ID/name/category. |
| `category_performance.csv` | Completed-order aggregates by category. |
| `channel_performance.csv` | Completed-order aggregates by customer `acquisition_channel`. |
| `marketing_performance.csv` | Campaign aggregates by campaign ID/name/channel, including activity days, counts, spend, reported revenue, verified orders and revenue, unverified revenue, CTR, CPC, click-to-conversion rate, and ROAS. |

Sales aggregate outputs carry `completed_orders`, `line_count`, `units_sold`, gross sales, discounts, net sales, estimated COGS, estimated gross profit, tax, and shipping. Amounts in CSVs are formatted as two-decimal strings. Business rollups contain completed orders only; `cleaned_sales.csv` retains accepted cancelled and refunded rows for review.

## Deferred schema components

The following objects appear in earlier target-design material but do **not** exist in the current database: typed staging table, dedicated quality-issue table, SQL analytical views, `app_state`/active-run pointer, and a UI for upload or run-history selection. The current names are `pipeline_runs`, `raw_records`, `clean_customers`, `clean_products`, `clean_sales`, `clean_marketing`, `rejected_records`, and `analytics_results`; do not substitute proposed names such as `ingestion_run`, `stg_row`, `dq_issue`, or `v_fact_sales_line` when querying the implemented SQLite file.
