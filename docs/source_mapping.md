# Synthetic export-to-canonical mapping

The pipeline reads four local CSV snapshots: `sales.csv`, `customers.csv`, `products.csv`, and `marketing.csv`. The examples below are invented export layouts, not tested integrations with commerce, CRM, catalog, or advertising services. All IDs, amounts, and records are entirely synthetic. An operator must prepare these CSVs before calling the pipeline; this document adds no connector or automatic export mapper.

## Snapshot scope and shared conventions

Use one business scope, one consistent snapshot cutoff, and the same ID namespace across all four files. Scope is not an input column. Combine stores or accounts only after prefixing IDs to avoid collisions, including foreign keys and any claimed order IDs. Database keys are scoped by pipeline `run_id`; the four inputs are complete snapshots, not incremental updates.

Keep identifiers as strings, including leading zeroes. Column names are exact and case-sensitive. Dates must be `YYYY-MM-DD`; resolve timestamp timezone and calendar-day boundaries before export. Empty cells remain missing values. Money is a plain nonnegative decimal with at most two fractional digits, without symbols or thousands separators. Do not silently repair rejected source records during mapping.

Sales and marketing currencies must agree. The current demo policy infers the most frequent syntactically valid three-letter token across their rows, with an alphabetical tie-break, and rejects other currencies. It does not perform FX conversion or consult a currency registry. Product costs have no currency column and must be expressed in the selected reporting currency before export.

## Order-line export → `sales.csv`

One canonical row represents one order line, not an order total. For a synthetic order `ORD-000001`, line `OL-0000001` could reference customer `C-00001` and product `P-0001`.

| Example export field | Canonical field | Example / mapping rule |
|---|---|---|
| `line_reference` | `order_line_id` | `OL-0000001`; unique within the snapshot |
| `order_reference` | `order_id` | `ORD-000001`; repeats across the order's lines |
| `placed_on` | `order_date` | `2026-01-21`; resolved business calendar date |
| `buyer_reference` | `customer_id` | `C-00001`; same namespace as customers |
| `item_reference` | `product_id` | `P-0001`; same namespace as products |
| `units` | `quantity` | `2`; positive whole number |
| `price_per_unit` | `unit_price` | `25.00`; transaction price before line discount |
| `line_discount` | `discount_amount` | `5.00`; total line discount, not a percentage |
| `allocated_tax` | `tax_amount` | `3.60`; line-allocated tax |
| `allocated_delivery` | `shipping_amount` | `2.00`; line-allocated shipping |
| `transaction_currency` | `currency_code` | `USD` |
| `fulfillment_state` | `order_status` | Map explicitly to `completed`, `cancelled`, or `refunded` |

For this line, gross merchandise sales are `50.00` and net merchandise sales are `45.00`. Tax and shipping are separate from merchandise revenue. If an export supplies only order-level discount, tax, or shipping, allocate each across lines upstream using a documented rule and reconcile the allocated totals. Repeating the entire order amount on every line would overcount it.

All lines of an order must agree on date, customer, currency, and status. Conflicting order groups are rejected. Accepted cancelled and refunded lines remain in cleaned sales; business rollups include completed orders only. Partial refunds, settlement, and accounting recognition are outside this model.

## Customer export → `customers.csv`

One row represents one customer in the snapshot. Names, emails, phone numbers, addresses, and payment details are excluded from this contract.

| Example export field | Canonical field | Example / mapping rule |
|---|---|---|
| `buyer_reference` | `customer_id` | `C-00001`; unique and referenced by sales |
| `registered_on` | `signup_date` | `2025-12-30` |
| `country` | `country_code` | `US`; two ASCII letters, normalized to uppercase |
| `locality` | `city` | `New York`; nonblank source text |
| `first_touch_channel` | `acquisition_channel` | `organic_search`; nonblank customer attribute |

Country validation checks syntax, not a live registry. Customer acquisition channel supplies the sales channel dimension; it is separate from marketing campaign channel. Do not replace it with an inferred campaign-to-order relationship.

## Catalog export → `products.csv`

One row represents one product at the current snapshot. Variant-level sales require a matching variant-level product identifier; do not join a variant ID to a parent product ID without an explicit upstream mapping.

| Example export field | Canonical field | Example / mapping rule |
|---|---|---|
| `item_reference` | `product_id` | `P-0001`; unique and referenced by sales |
| `display_title` | `product_name` | `Canvas tote`; nonblank |
| `merchandise_group` | `category` | `Accessories`; nonblank |
| `current_cost_per_unit` | `unit_cost` | `3.84`; reporting-currency catalog cost |
| `available_flag` | `is_active` | `true`; accepted tokens include `true/false`, `1/0`, `yes/no` |

Estimated COGS uses the current same-run cost multiplied by sold quantity. Historical cost-at-sale and operating expenses are not available. Category spelling variants may be normalized by the pipeline's deterministic frequency rule.

## Campaign-day export → `marketing.csv`

One row represents one campaign on one activity date. The composite key is (`campaign_id`, `activity_date`). Duplicate campaign-day rows are rejected, not summed. If an export is split by placement, device, or ad, aggregate upstream to this grain without double-counting metrics.

| Example export field | Canonical field | Example / mapping rule |
|---|---|---|
| `campaign_reference` | `campaign_id` | `CMP-001`; namespace by account if required |
| `report_day` | `activity_date` | `2026-01-21` |
| `campaign_title` | `campaign_name` | `Brand search`; nonblank |
| `media_channel` | `channel` | `paid_search`; distinct from customer acquisition channel |
| `served_impressions` | `impressions` | `1000`; nonnegative whole number |
| `link_clicks` | `clicks` | `40`; nonnegative and no greater than impressions |
| `reported_conversions` | `conversions` | `2`; nonnegative; above-click values produce warnings |
| `media_cost` | `spend_amount` | `10.00`; reporting currency |
| `reported_revenue` | `attributed_revenue` | `45.00`; source-reported attribution |
| `account_currency` | `currency_code` | `USD` |
| `claimed_orders_json` | `order_claims` (optional) | `[{"order_id":"ORD-000001","amount":"45.00"}]` |

### Optional order claims

`order_claims` may be absent, empty, or a JSON list of objects containing a string `order_id` and an amount string. Each claim references an order, not an individual order line. A CSV writer must quote the JSON cell and escape its internal quotes. For example, the encoded cell is `"[{""order_id"":""ORD-000001"",""amount"":""45.00""}]"`.

The benchmark namespaces embedded order IDs with the same copy prefix used for sales. For copy 1, `ORD-000001` becomes `copy000001__ORD-000001` in both places. It leaves amounts unchanged and tolerates a missing column, blank cell, or empty list. Malformed JSON and non-list values are retained rather than repaired. Missing or non-string claim IDs remain unchanged.

For the example above, assume the line is the entire completed order. The `45.00` claim matches net sales, not the `50.60` total with tax and delivery. The order ID must come from the platform’s conversion export or a documented crosswalk. Never create a match using only a date, channel or amount. Without the field, reported revenue remains unverified. Confirm the source uses the same business date as the order: this implementation does not support delayed, fractional or multi-touch credit. See [KPI definitions](kpi_definitions.md) for the exact rules.

## Local benchmark

See [measured file sizes and run times](performance.md). To repeat the same test from the repository root:

```bash
uv run --python 3.14.6 python scripts/benchmark_pipeline.py --scales 1 10 50 --repeats 3
```

The harness repeats the four input CSVs with consistently prefixed IDs per copy. It preserves duplicate IDs within each copy, missing IDs, orphan references, whitespace defects, invalid dates, and invalid numeric values. It does not replicate the separate issue-inventory CSV or manufacture issues. Non-ID labels, dates, and currencies are unchanged, so aggregate category/date cardinality differs from a growing real business. Optional claim JSON is reserialized when IDs change; the harness is not a byte-for-byte copy of the fixture.

JSON on stdout contains per-file on-disk byte sizes, written input row counts, observed source/accepted/rejected counts, issue and warning counts, database counts, reconciliation totals, and elapsed wall time for each repeat. Per-scale summaries report minimum, median, and maximum duration. Counts come from the pipeline, not assumptions that rejection or warning counts scale linearly.

Timing covers only `run_pipeline`, including CSV loading, validation, cleaning, transforms, exact-input archiving, SQLite publication, and CSV output writes. Imports, fixture preparation, and temporary-directory cleanup are excluded. Each repeat uses fresh temporary database, archive, and output paths; all are removed on exit. Shared project data and outputs are never used as write targets. Repeats share the process and may benefit from OS filesystem caches; these are local synthetic timings, not cold-cache, memory, concurrency, dashboard, connector, or production-capacity benchmarks.
