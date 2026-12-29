# E-Commerce DataOps Automation — Requirements

**Status:** Core CSV-to-SQLite ETL, report exports, read-only Streamlit dashboard, native/ECharts visualizations, deterministic local workflows, versioned events, and optional webhook boundaries implemented. A synthetic demo is deployed at [Streamlit Community Cloud](https://ecommerce-dataops-automation.streamlit.app/). Captured synthetic Manus screenshots document the event-summary interface; account-specific Manus/n8n configuration and full interactive verification of the hosted deployment remain unverified. GitHub Actions runs the pinned checks remotely, with generated-output drift identified and corrected after commit `63afe33`. Browser upload, typed staging, SQL analytical views, active-run pointer, and run-history UI remain deferred.
**Scope:** A small, single-user e-commerce data consolidation and reporting MVP
**Data policy:** Project fixtures, tests, screenshots, and demonstrations use synthetic data only.

## Implementation status at a glance

The requirements below describe the product scope and future acceptance goals. The table separates capabilities delivered in the current MVP from deferred or explicitly unimplemented features.

| Capability | Status |
|---|---|
| Fixed-name CSV ingestion | Implemented |
| Data-quality validation | Implemented |
| Rejected-row lineage | Implemented |
| SQLite persistence | Implemented |
| Streamlit dashboard | Implemented |
| Browser file upload | Deferred |
| Run-history selector | Deferred |
| Typed staging table | Deferred |
| Production authentication | Not implemented |

## Business problem

An e-commerce SME receives sales, customer, product, and marketing data in separate CSV files. The files may use inconsistent values or contain duplicates, missing keys, invalid dates, and broken references. Management needs one repeatable process that preserves source evidence, identifies bad records, and produces business KPIs from accepted data.

The MVP will accept one complete four-file snapshot per run. It will validate the files, retain the originals, clean valid records, report exceptions, and publish a dashboard. It will not connect to live commerce, advertising, or accounting systems.

## Users and operating model

The intended primary user is an owner, operations lead, or analyst at an SME. In the implemented local MVP, the operator places the four fixed-name CSVs in `data/raw/`, runs `uv run --python 3.14.6 python scripts/run_pipeline.py`, reviews validation outputs, and uses or downloads the resulting dashboard reports. The Streamlit app does not upload or modify source files.

The first version is a local, single-user application. A free-hosted synthetic-data demonstration is possible, but the SQLite database and uploaded files must not be presented as durable hosted storage unless the chosen host provides persistent storage.

## Functional requirements

| ID | Requirement | Acceptance evidence |
|---|---|---|
| FR-01 | Accept exactly one sales, customer, product, and marketing CSV for a run. Identify datasets by upload slot, not by guessed filename. | Uploading four files creates one run; a missing or repeated dataset prevents publication. |
| FR-02 | Preserve each uploaded file unchanged and record its dataset, original filename, byte size, row count, receipt time, and SHA-256 checksum. | A run can be traced to its original file; checksum remains stable. |
| FR-03 | Store source-row values and typed staging results separately from cleaned data. | A rejected row can be traced from issue report to source file and row number. |
| FR-04 | Validate headers, encodings, data types, required values, keys, business rules, and cross-file references. | Invalid file structure fails the run; invalid rows appear in the exception report with rule codes. |
| FR-05 | Normalize identifiers and labels without converting identifiers to numbers. Trim surrounding whitespace and preserve leading zeroes. | An identifier such as `00042` remains `00042`; normalized values are reproducible. |
| FR-06 | Reject ambiguous duplicate keys instead of selecting an arbitrary “first” row. | All rows in a duplicate-key group are rejected and reported. |
| FR-07 | Keep valid rows and rejected rows distinct. Do not silently discard failures. | Accepted and rejected counts reconcile to parsed data-row counts. |
| FR-08 | Enforce customer and product references for sales lines. Do not publish a line whose customer or product is absent from that run’s cleaned dimension. | Dangling references are rejected with a field-specific issue. |
| FR-09 | Publish cleaned records and analytical views for a run only after all required processing succeeds. Keep the previous active run if the new run fails. | An injected transformation or database failure leaves the active-run pointer unchanged. |
| FR-10 | Show run status, input counts, accepted/rejected counts, and data-quality issues. | The user can inspect issues by dataset, rule, severity, and source row. |
| FR-11 | Show sales, order, product, customer, estimated gross-profit, and marketing KPIs with period filters and interactive Streamlit native/ECharts charts. | The displayed metrics agree with tested KPI functions and their definitions. |
| FR-12 | Export KPI summaries and quality exceptions as CSV. Allow accepted or rejected records to be downloaded for review where appropriate. | Downloaded files contain the selected run and use documented field names. |
| FR-13 | Retain prior runs for audit and allow the user to identify the active run. | Run history shows timestamps, status, and counts; charts default to the active run. |
| FR-14 | Use deterministic, repeatable transformations. Reprocessing identical files produces identical cleaned records and KPIs. | A repeat-run integration test verifies data and metric equivalence. |
| FR-15 | Provide friendly errors for missing files, invalid CSV structure, and database failures. Log technical context without secrets or customer-level PII. | User-facing messages include a run reference and next step; logs contain no credentials. |

### Current implementation boundary

This is a product requirements document, not a claim that every listed requirement is complete. FR-01's browser upload slots, the uploaded-file receipt metadata in FR-02, FR-03's typed staging table, FR-09's SQLite analytical views and active-run pointer, and FR-13's run-history/selection UI are deferred. The current code validates fixed-name CSV inputs from a local directory, stores raw row JSON and cleaned rows in SQLite, writes complete run-scoped CSV reports, and selects the latest SQLite run for the read-only dashboard. NFR-05's file-size and row-count limits are not implemented. These are remaining acceptance goals, not delivered features.

### Automation requirements and status

The platform also includes a provider-independent local automation layer. Implemented parts include versioned aggregate-only events, SQLite outbox/execution logging, deterministic report workflows, optional outbound HTTPS adapters, and manual event replay. Local operation does not require Manus, n8n, or an LLM. The repository includes captured synthetic Manus UI evidence, but account-specific external delivery remains unconfigured. No inbound API, recurring scheduler process, or automated source-data mutation is implemented. See [automation status](automation/overview.md).

### Input CSV contract

Headers are case-sensitive, exact, and independent of column order. Each listed column is required unless explicitly marked optional. Missing columns, duplicate headers, an unparseable file, or a file whose required headers do not match its fixed filename fail the run. Extra columns are retained in the raw file, ignored by transformations, and reported as a warning. The detailed contracts and types are in [data_dictionary.md](data_dictionary.md).

| File | Grain | Natural key | Required fields |
|---|---|---|---|
| Sales | One order line | `order_line_id` | `order_line_id`, `order_id`, `order_date`, `customer_id`, `product_id`, `quantity`, `unit_price`, `discount_amount`, `tax_amount`, `shipping_amount`, `currency_code`, `order_status` |
| Customers | One customer | `customer_id` | `customer_id`, `signup_date`, `country_code`, `city`, `acquisition_channel` |
| Products | One product | `product_id` | `product_id`, `product_name`, `category`, `unit_cost`, `is_active` |
| Marketing | One campaign per activity date | (`campaign_id`, `activity_date`) | `campaign_id`, `activity_date`, `campaign_name`, `channel`, `impressions`, `clicks`, `conversions`, `spend_amount`, `attributed_revenue`, `currency_code`; optional `order_claims` |

The four files in a run represent full snapshots, not incremental changes. Sales and marketing money must use the same single reporting currency for a run. Currency conversion is out of scope.

## Non-functional requirements

| ID | Requirement | MVP target or control |
|---|---|---|
| NFR-01 | Reproducibility | Use uv with Python 3.14.6, lock runtime and development dependencies in `uv.lock`, and document setup, run, and test commands. Transformations are deterministic and run-scoped. |
| NFR-02 | Data integrity | Use SQLite primary keys, foreign keys, checks, transactions, and a publish pointer. Enable SQLite foreign-key enforcement on every connection. |
| NFR-03 | Source traceability | Keep the uploaded source file and row number for every parsed row; store a checksum and rule code for each issue. |
| NFR-04 | Privacy | Use synthetic data exclusively in project assets and portfolio demos. Exclude names, emails, addresses, and payment data from the input contract. Do not commit databases, uploads, or secrets. |
| NFR-05 | Security | Validate upload extension, size, encoding, headers, and row count. Keep file paths within the configured data directory. Do not execute uploaded content. |
| NFR-06 | Performance | Target up to 100,000 data rows per CSV and 25 MB per file on a reference development machine. Target an end-to-end run under 30 seconds and a dashboard response under 3 seconds after load; these are targets, not measured limits. See [benchmark scope and observations](performance.md). |
| NFR-07 | Reliability | A failed run never replaces the last published run. Database writes for cleaned records and analytical publication are transactional. Raw files are retained even when validation fails. |
| NFR-08 | Usability | Show concise validation summaries before charts; make unavailable KPIs visibly unavailable rather than displaying zero. Use labels, currency units, and date ranges. |
| NFR-09 | Maintainability | Separate ingestion, validation, persistence, transformations, KPI logic, exports, and UI. Keep SQL schema under version control. |
| NFR-10 | Portability | Run locally with open-source Python packages and SQLite. Do not require paid services, proprietary databases, or Manus services. |
| NFR-11 | Availability and concurrency | MVP is single-process and single-user. SQLite is not a multi-user, horizontally scaled warehouse. No uptime SLA is claimed. |
| NFR-12 | Accessibility | Use readable labels and text summaries alongside charts; do not rely on color alone to communicate a quality state. |

## Data-quality and publication policy

Structural failures stop the run before cleaned records are published. Row-level failures create an issue and reject the affected row. Group-level failures, such as conflicting order attributes across lines, reject all rows in the affected order. Rows with non-blocking warnings remain usable and are visibly flagged.

A run can publish with rejected rows if at least one valid sales line, one valid customer, and one valid product remain. A marketing file with no accepted rows does not block sales publication; marketing KPIs show “No valid marketing data.” If any required entity has no accepted rows, the run fails and the previous active run remains active. There is no arbitrary rejection-rate threshold in the MVP.

## Out of scope

The first version does not include live API connectors, scheduled ingestion, incremental CDC, multi-currency conversion, partial line refunds, marketing attribution modeling, authentication, role-based access, multi-tenant operation, a cloud warehouse, a production backup service, or guaranteed persistent free hosting. It does not claim production readiness.

## Assumptions requiring SME confirmation before live use

- Source owners can supply stable IDs and complete snapshots for the same reporting run.
- An order has one customer, date, currency, and status across all its lines.
- `completed`, `cancelled`, and `refunded` describe the whole order; partial refunds are not represented.
- Conversions remain source-reported. The pipeline verifies itemized attributed revenue against unique completed orders and reports the unmatched balance.
- All monetary amounts use a single currency with two decimal places in one run.
- Product `unit_cost` is a current snapshot estimate used for estimated cost of goods sold and gross profit. Historical supplier costs and accounting gross profit are not available from this source.
- Country values are ISO 3166-1 alpha-2 codes; dates are calendar dates in ISO `YYYY-MM-DD` format.
- The portfolio application and supplied examples use synthetic data only. Use of real business data requires a separate privacy, security, and retention review.
