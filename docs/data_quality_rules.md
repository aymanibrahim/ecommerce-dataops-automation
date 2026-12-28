# Data quality rules

This catalogue reflects `src/ecommerce_dataops/data_loader.py`, `src/ecommerce_dataops/schema_validator.py`, `src/ecommerce_dataops/data_quality.py`, and `src/ecommerce_dataops/data_cleaner.py`. A rule finding preserves the source dataset and one-based source data-row number where applicable. Errors with a rejection disposition prevent that row from entering clean outputs; warnings remain accepted. No row is silently removed.

## File- and schema-level behavior

| Condition | Outcome | Implemented behavior |
|---|---|---|
| Raw input directory or a required fixed-name file is missing | Fail run | `DataLoadError` names the absent directory/file. Required names are `sales.csv`, `customers.csv`, `products.csv`, and `marketing.csv`. |
| File cannot be read as UTF-8 CSV, is empty, has no header/data rows, or has malformed row structure | Fail run | Loading stops with a useful error; no clean run is published. |
| Duplicate CSV header names | Fail run | Rejected before Pandas field interpretation. |
| Required column missing | Fail run | `SchemaValidationError` identifies the file and missing column names. Column order is not significant. |
| Extra column present | Warning (`FILE_EXTRA_COLUMN`) | Raw input is retained and the extra column is ignored by clean transformations. |
| Original bytes | Preserve | `scripts/run_pipeline.py` archives the four inputs under `data/raw_archive/<run_id>/` before schema validation and checks the copied SHA-256 hashes. |

There is no configured upload UI, file-size limit, or row-count limit in the current CLI implementation.

## Row and group rules

| Rule code | Severity / disposition | Trigger and handling |
|---|---|---|
| `VALUE_REQUIRED` | Error / reject row | Any contract-required value is blank after trimming. |
| `KEY_DUPLICATE` | Error / reject every duplicate row | Duplicate `order_line_id`, `customer_id`, `product_id`, or (`campaign_id`, `activity_date`). Legitimate repeated sales `order_id` values are not duplicate sales keys. |
| `VALUE_INVALID_DATE` | Error / reject row | A nonblank `order_date`, `signup_date`, or `activity_date` is not a real date in exact ISO `YYYY-MM-DD` form. |
| `VALUE_INVALID_INTEGER` | Error / reject row | Sales quantity or a marketing count cannot be parsed as a whole number. |
| `VALUE_QUANTITY_NONPOSITIVE` | Error / reject row | Sales quantity is zero or negative. |
| `VALUE_COUNT_NEGATIVE` | Error / reject row | Marketing impressions, clicks, or conversions is negative. |
| `VALUE_INVALID_MONEY` | Error / reject row | A monetary amount is malformed, negative, non-finite, or has more than two fractional digits. Sales prices/discount/tax/shipping, product unit cost, and marketing spend/attributed revenue are checked. |
| `ORDER_STATUS_INVALID` | Error / reject row | Sales `order_status` is not `completed`, `cancelled`, or `refunded` after case normalization. |
| `DISCOUNT_EXCEEDS_GROSS` | Error / reject row | `discount_amount` exceeds `quantity × unit_price`. |
| `COUNTRY_CODE_INVALID` | Error / reject row | `country_code` is not exactly two ASCII letters. The code does not validate membership in a country registry. |
| `BOOLEAN_INVALID` | Error / reject row | Product `is_active` is not one of `true`/`false`, `1`/`0`, or `yes`/`no` (case-insensitive). |
| `MARKETING_CLICKS_GT_IMPRESSIONS` | Error / reject row | `clicks > impressions`. |
| `MARKETING_CONVERSIONS_GT_CLICKS` | Warning / keep row | `conversions > clicks`; retained because platform reporting may include view-through attribution. |
| `ORDER_ATTRIBUTE_CONFLICT` | Error / reject whole order group | Sales lines with the same `order_id` disagree on order date, customer, currency, or status. Status/currency casing is normalized for this comparison. |
| `FK_CUSTOMER_MISSING` | Error / reject sales row | `customer_id` does not resolve to an accepted customer in the same run. |
| `FK_PRODUCT_MISSING` | Error / reject sales row | `product_id` does not resolve to an accepted product in the same run. |
| `CATEGORY_INCONSISTENT` | Warning / normalize | Product category differs by case or whitespace from the deterministic canonical spelling. The spelling used most often wins; a tie is resolved alphabetically. Whitespace is collapsed in the clean output. |
| `CITY_NAME_INCONSISTENT` | Warning / preserve | A city matches an explicit alias or known casing variant. The clean customer export trims surrounding whitespace but does not replace city aliases with inferred canonical values. |
| `CURRENCY_CODE_INVALID` | Error / reject row | A nonblank sales/marketing currency token is not exactly three alphabetic characters. It does not participate in run-currency inference. |
| `CURRENCY_MISMATCH` | Error / reject row | A syntactically valid sales/marketing code differs from the selected run currency. No conversion is performed. |

Issue IDs are assigned deterministically after sorting findings. Some rejected rows have multiple findings. Group rejections can mark every line in a conflicting order. These details appear in `quality_report.csv`; rejected records include a semicolon-separated set of reason codes plus JSON details and the raw parsed row.

## Currency selection: explicit policy and risk

For each run, count only syntactically valid, nonblank three-letter currency tokens across sales and marketing. The most frequent code is selected; alphabetical order breaks ties. Malformed tokens are reported separately and excluded from the frequency count. Valid rows using other currencies are rejected. Product `unit_cost` is interpreted in the selected run currency because the product contract has no separate currency field.

This deterministic policy keeps the demo from summing unlike currency units, but the majority code is not necessarily the SME's intended reporting currency. Confirm this business policy before using any data other than the supplied synthetic fixtures. A future design could require an explicit currency setting or fail a mixed-currency run.

## Cleaning behavior and lineage

- All original input files are archived; loader frames retain source text for validation.
- Accepted records keep `source_row_number`. Identifiers remain strings; labels are trimmed.
- Valid date values remain ISO date strings; monetary values are converted via `Decimal` and persisted in SQLite as integer minor units.
- Country/currency/status/Boolean casing is standardized as documented in the code and contract.
- Category spelling/whitespace variants are canonicalized by the deterministic mode rule. City source values are preserved.
- Every rejected row is exported with its dataset, source row, key, reasons, detailed findings, and raw record JSON. Raw bytes remain separately archived.
- `cleaned_sales.csv` includes all accepted order statuses; sales KPI/analytical rollups use completed lines only.

## Run publication and failure handling

The loader and schema checks fail the run for structural or file-level problems. The pipeline requires at least one accepted customer, product, and sales row to publish. Marketing may have zero accepted rows without blocking sales publication. It writes a complete run-scoped report snapshot and then publishes SQLite rows transactionally; only after that does it update flat compatibility exports. The dashboard selects the snapshot associated with the latest SQLite metadata when possible. If the SQLite file is absent, it displays a neutral information note and falls back to flat exports; a genuine SQLite read error remains a warning.

## Dashboard data-quality measures

- **Overall quality score:** sum of accepted source rows across the four datasets divided by total source rows, expressed as a percentage. Warning-only rows count as accepted.
- **Valid / rejected records:** totals from dataset summary rows in `quality_report.csv`.
- **Duplicate, missing, invalid, and referential-integrity cards:** distinct affected dataset/source-row pairs for the corresponding finding groups. A row may appear in more than one group; card values are not additive.
- **Issue findings:** finding count, not rejected-row count. One row may produce multiple findings.

The dashboard does not imply that every issue category is mutually exclusive or that warnings reduce the quality score.

## Campaign reconciliation decisions

Campaign verification follows row validation. An unverifiable sales claim does not erase campaign spend, change conversion counts, or cause another source-row rejection. The ledger uses `verified`, `no_revenue`, `missing_evidence`, `invalid_evidence`, `total_mismatch`, `duplicate_claim`, `rejected_sales_line` (only part of the order survived), `unknown_order` (no accepted order), `not_completed`, `date_mismatch`, `currency_mismatch` and `amount_mismatch`. These decisions are distinct from the source-quality score. See the [matching policy](kpi_definitions.md) for exact precedence and scope.
