# E-Commerce DataOps & AI Automation Platform — Architecture

**An End-to-End Data Engineering Project for E-Commerce Data Integration.**

*Applying DataOps principles to transform disconnected commerce data into reliable business insights.*

## Scope and implementation status

The project is a local, single-user batch ETL pipeline, read-only Streamlit dashboard, and provider-independent local automation package. It processes four fixed-name synthetic CSVs, preserves their original bytes, validates and cleans rows, writes run-scoped records to SQLite, and publishes reports. Deterministic workflows consume completed report snapshots and write JSON and Markdown summaries.

The installable source package is `src/ecommerce_dataops/`. Automation is consolidated under `src/ecommerce_dataops/automation/`, the optional AI boundary is in its `ai/` subpackage, and n8n templates are under `integrations/n8n/`. The project is synchronized and run with uv using Python 3.14.6.

The core `run_pipeline()` function remains independent of automation providers. The `scripts/run_pipeline.py` CLI adds an optional, best-effort lifecycle-event bridge. Local delivery is the default. Optional Manus and n8n webhook adapters are implemented but require account-specific configuration; captured synthetic Manus UI evidence is documented separately. No inbound API service is implemented. GitHub Actions runs the pinned checks remotely; commit `63afe33` exposed tracked-output drift and failed one dashboard assertion before the reproducible exports were restored.

## Implemented architecture

```mermaid
flowchart LR
    A[Four CSV exports] --> B[Archive and validate]
    B --> C[Rejected rows and reasons]
    B --> D[Clean data and verify orders]
    D --> E[(SQLite and CSV reports)]
    E --> F[Streamlit dashboard]
    E --> G[Automated summaries]
```

## ETL lifecycle

1. `src/ecommerce_dataops/data_loader.py` reads exactly `sales.csv`, `customers.csv`, `products.csv`, and `marketing.csv` as strings. It validates file readability and records row counts, byte sizes, source paths, and SHA-256 checksums.
2. The pipeline derives a deterministic `run_id` from input hashes, copies the exact input bytes to `data/raw_archive/<run_id>/`, and verifies the copied checksums.
3. `src/ecommerce_dataops/schema_validator.py` stops on missing or duplicate required headers. Extra fields are reported as warnings.
4. `src/ecommerce_dataops/data_quality.py` applies field, key, currency, business, group, and same-run referential checks. `src/ecommerce_dataops/data_cleaner.py` separates accepted rows and a rejection ledger with source row numbers and stable rule codes.
5. `src/ecommerce_dataops/transformations.py` derives financial measures and report aggregates. `attribution.py` checks explicit campaign claims against complete orders. `pipeline.py` independently recomputes eligible order amounts and validates the revenue split before publication. See [reconciliation rules](kpi_definitions.md) and [local timings](performance.md).
6. A complete report snapshot is written to `outputs/runs/<run_id>/`. The SQLite business database is published in a transaction. Flat `outputs/*.csv` compatibility exports are refreshed afterward.
7. `src/ecommerce_dataops/dashboard_data.py` uses latest-run metadata to select a corresponding snapshot. If the SQLite file is absent, the dashboard shows a neutral information note and reads the flat CSV exports; this CSV-only mode is expected on Streamlit Community Cloud. Genuine SQLite read errors remain warnings.

The dashboard is read-only. It has no upload form, does not start ETL, and does not change stored data.

## Data layers and storage

| Layer | Representation | Behavior |
|---|---|---|
| Raw input | `data/raw/` and `data/raw_archive/<run_id>/` | Local inputs are excluded from Git. The archive preserves exact file bytes. |
| Parsed source | In-memory Pandas frames and `raw_records` JSON | Parsed values are not a byte-identical substitute for the archived files. |
| Staging and validation | In-memory string-valued frames and a `QualityAudit` result | No persisted typed staging table exists. Findings retain dataset, source row, field, rule, severity, disposition, raw value, and message in report outputs. |
| Accepted | `clean_customers`, `clean_products`, `clean_sales`, `clean_marketing` and matching CSVs | Accepted rows only. IDs remain strings; SQLite stores money in integer minor units. |
| Rejected | `rejected_records` and `rejected_records.csv` | Rows retain rejection reasons and raw-record JSON; findings are summarized in `quality_report.csv`. |
| Analytical | Python transformations, `analytics_results`, and 12 report CSVs | Sales rollups use completed orders. Verified campaign revenue is a subset of completed sales, never an addition. |
| Presentation | Streamlit native components and ECharts | Read-only filters, charts, issue findings, and downloads. |

The business database contains `pipeline_runs`, `source_files`, `raw_records`, `clean_customers`, `clean_products`, `clean_sales`, `clean_marketing`, `rejected_records`, and `analytics_results`. There is no typed staging table, dedicated SQL quality-issue table, analytical SQL view, active-run pointer, or run-history selector.

The separate `outputs/automation/automation.sqlite3` database contains `automation_executions` and `event_outbox`. These tables do not participate in business KPI calculations. The outbox stores an event before attempting delivery and reuses its `event_id` for replay. Network delivery is at-least-once; receiver-side event-ID deduplication is required.

## Automation and event boundaries

`uv run --python 3.14.6 python scripts/run_pipeline.py` emits lifecycle events through a best-effort adapter. Its `run_pipeline()` function does not import or call automation code. The CLI can skip event journaling with `--no-automation-events`; if the outbox or provider setup fails, ETL continues and logs only a safe error category.

The versioned event envelope uses schema `1.0`, a UTC timestamp, canonical project slug `ecommerce-dataops-automation`, a unique event ID, execution/run IDs, status, and aggregate-only data. The CLI emits `pipeline.started`, `pipeline.completed`, `data_quality.completed`, and `kpi.report_generated`; caught pipeline failures emit `pipeline.failed`. Workflow execution emits `kpi.report_generated` when applicable, followed by `automation.completed` or `automation.failed`.

`data_quality.critical_issue` is reserved in the event contract but not emitted. No business-approved threshold defines a critical row-level issue. Structural validation failures stop ETL; row-level rejections are surfaced without automatically blocking a published run.

The five local workflows are daily business intelligence, data-quality investigation, marketing performance, weekly executive insights, and static pull-request review. They consume published snapshots and reuse project KPI definitions. They write JSON and Markdown under `outputs/automation/`. They do not call an LLM, send emails, modify source data, post GitHub comments, approve changes, or merge pull requests.

## Optional integration and security model

`LocalProvider` is the default. A user may configure `AUTOMATION_PROVIDER=manus` or `n8n`, set `WEBHOOK_ENABLED=true`, and provide a webhook URL and authentication header through environment variables. The sender requires HTTPS outside loopback tests, bounds request timeouts and retries, and sends `Idempotency-Key` equal to `event_id`. It retries network failures, HTTP 429, and server errors; it does not read or log response bodies. Misconfiguration leaves events available in the local outbox rather than blocking report generation.

The Manus adapter posts to a user-created Automations Webhook Trigger. It does not create Manus automations or call the Manus API. The n8n adapter posts to a user-created Webhook node. Neither provider has been configured or exercised in this project. See the [automation docs](automation/overview.md) and [security notes](automation/security.md).

The optional LLM adapter is inert unless a caller supplies an HTTPS endpoint, explicit key, and injected transport. It accepts sanitized numeric aggregates only. The deterministic report workflows do not call it and do not rely on it for financial calculations.

There is no inbound FastAPI or webhook receiver. File snapshots and outgoing webhooks meet the initial integration needs without an always-on service, inbound attack surface, or additional dependency.

## Dashboard visualization

Simple monthly revenue uses native `st.bar_chart`. Daily revenue, acquisition-channel and category sales, top products, order-status distribution, and campaign spend use `st.echarts_chart` with option builders in `src/ecommerce_dataops/dashboard_charts.py`. Options carry accessible descriptions and remain separate from ETL/KPI code. Chart helper tests and Streamlit AppTest cover the migrated interface. No separate ECharts package is needed, and Plotly is not required.

## Design choices for an SME portfolio project

- **Low operating overhead:** Python, Pandas, SQLite, and Streamlit run locally without a database server or paid service.
- **Traceable data:** original bytes, source checksums, accepted/rejected dispositions, and report snapshots remain distinct.
- **Repeatable reporting:** stable run IDs, exact-cent reconciliation, run-scoped SQLite rows, and deterministic workflow templates limit hidden state.
- **Provider choice:** the core data path works without Manus, n8n, webhooks, or LLM services. Local scripts can also be invoked by cron or Task Scheduler.
- **Honest scope:** authentication, durable hosted storage, real source integrations, production-scale performance tests, remote GitHub CI, and external provider runs remain unverified or deferred.

See [setup and deployment](setup_guide.md), [project limitations](project_limitations.md), and [automation setup](automation/local_automation.md) for commands and remaining boundaries.
