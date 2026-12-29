# E-Commerce DataOps Automation

**An End-to-End Data Integration, Data Quality and KPI Automation Project**

*Applying DataOps principles to transform disconnected e-commerce data into reliable business insights.*

<img src="screenshots/o1_overview.jpeg" alt="Overview" width="1000">

[![Python 3.14.6 tests](https://github.com/aymanibrahim/ecommerce-dataops-automation/actions/workflows/tests.yml/badge.svg)](https://github.com/aymanibrahim/ecommerce-dataops-automation/actions/workflows/tests.yml)

**Live demo:** [ecommerce-dataops-automation.streamlit.app](https://ecommerce-dataops-automation.streamlit.app/)

This project uses synthetic sales, customer, product, and marketing CSVs to demonstrate traceable data validation, accepted/rejected record handling, SQLite storage, reconciled KPIs, an interactive dashboard, and deterministic reporting workflows.

| Check | Result |
|---|---|
| Python version | 3.14.6 |
| Test suite | Passing |
| Dependency check | Passing |
| Compile check | Passing |
| Synthetic data only | Yes |
| Streamlit demo | Available |

> **Scope:**

> The pipeline, dashboard, local automation workflows, event validation/outbox, and test suite are implemented.

> The public repository and Streamlit Community Cloud demo are available at [ecommerce-dataops-automation.streamlit.app](https://ecommerce-dataops-automation.streamlit.app/).

> Manus and n8n remain optional integrations; this repository includes screenshots documenting the Manus event-summary interface, while the webhook adapter remains user-configured.

> The repository uses GitHub Actions to verify Python 3.14.6 compatibility, dependency integrity, compilation, synthetic schema validation, and the full Pytest suite.

## Business problem
| sales | customers |
|---|---|
| <img src="screenshots/sl1_sales.png" alt="Sales" width="400"> | <img src="screenshots/cs1_customers.png" alt="Customers" width="400"> |

| products | marketing |
|---|---|
| <img src="screenshots/pr1_products.png" alt="Products" width="400"> | <img src="screenshots/mr1_marketing.png" alt="Customers" width="400"> |

| customers, marketing & products data quality | sales data quality |
|---|---|
| <img src="screenshots/dq1_data_quality_issues_1.png" alt="Sales" width="400"> | <img src="screenshots/dq2_data_quality_issues_2.png" alt="Customers" width="400"> |

Small e-commerce businesses often receive exports from separate tools with inconsistent identifiers, missing fields, invalid amounts, and broken references.

Manual consolidation makes it difficult to reproduce reports, explain exclusions, and distinguish campaign measures from verified order revenue.

This project demonstrates a lightweight, auditable path from synthetic source files to reconciled business reporting.


## Workflow

<img src="screenshots/w1_workflow.png" alt="Workflow" width="1000">

Parsed/staging frames are held in memory; a persisted typed staging table is not implemented.

The dashboard is read-only: it does not upload data or start ETL.

See [architecture](docs/architecture.md) for implemented layers, SQLite objects, and integration boundaries.


## Key capabilities

The implemented solution demonstrates:

- **Multi-source integration:** four documented CSV contracts, same-run foreign-key checks, raw-file hashing, and byte-preserving archiving.

- **ETL and data quality:** deterministic Python/Pandas validation, explicit accepted/rejected dispositions, issue reporting, and source-row lineage.

- **SQL and data modeling:** run-scoped SQLite tables, relational constraints, integer minor-unit storage for money, and repeatable publication.

- **Analytics and BI:** documented KPI definitions, exact-cent reconciliation, a read-only five-section Streamlit dashboard, filters, and downloads.

- **DataOps automation:** versioned JSON events, a SQLite outbox/execution log, deterministic report workflows, optional HTTPS webhooks, bounded retries, and event-ID idempotency.

- **Testing and CI:** Pytest coverage using synthetic fixtures and local mocks; GitHub Actions runs the same Python 3.14.6 and uv checks remotely.

The core `run_pipeline()` function is independent of Manus, n8n, and external LLM services. `scripts/run_pipeline.py` adds best-effort lifecycle journaling by default and supports `--no-automation-events`.


## Quickstart

1. Install dependencies with `uv`.
2. Generate the reproducible synthetic datasets.
3. Run the ETL pipeline.
4. Launch the Streamlit dashboard.
5. Inspect rejected records, KPI reconciliation, and downloadable reports.

The hosted demo uses synthetic CSV reports and is available at:
https://ecommerce-dataops-automation.streamlit.app/


## Streamlit dashboard

The dashboard contains Executive Overview, Sales Analytics, Marketing Analytics, Data Quality, and Data Export sections.

It reads pipeline CSV outputs and uses SQLite metadata to select a matching snapshot where available.

If the SQLite file is absent, it shows a neutral information note and falls back to flat CSV files; this is expected for the hosted read-only demo, which uses committed synthetic reports. Actual SQLite read errors remain warnings.

The sidebar shows global filters.

Daily revenue, sales by channel/category, top products, order status, and campaign expenditure use `st.echarts_chart` option builders with accessible descriptions. Monthly revenue uses native `st.bar_chart`. ECharts options and KPI calculations remain separate.

These screenshots show the local Streamlit dashboard with the synthetic demonstration data. The cards resize with the available space and follow the active theme.

| Dashboard tab | Screenshot |
|---|---|
| Executive Overview | <img src="screenshots/01_Executive_overview.png" alt="Executive Overview" width="800"> |
| Sales Analytics: Revenue Trends| <img src="screenshots/02_Sales_analytics_1.png" alt="Sales Analytics 1" width="800"> |
| Sales Analytics: Product Performance | <img src="screenshots/03_Sales_analytics_2.png" alt="Sales Analytics 2" width="800"> |
| Marketing Analytics: Campaign Metrics | <img src="screenshots/04_Marketing_analytics_1.png" alt="Marketing Analytics 1" width="800"> |
| Marketing Analytics: Campaign Performance | <img src="screenshots/05_Marketing_analytics_2.png" alt="Marketing Analytics 2" width="800"> |
| Data Quality: Overview | <img src="screenshots/06_Data_quality_1.png" alt="Data Quality 1" width="800"> | |
| Data Quality: Detected Issues | <img src="screenshots/07_Data_quality_2.png" alt="Data Quality 2" width="800"> |
| Data Export | <img src="screenshots/08_Data_export.png" alt="Data Export" width="800"> |

### Manus automation evidence

These screenshots document the Manus-side event-summary workflow for synthetic E-Commerce DataOps events.

They show received updates, the details of individual event envelopes, and the active trigger instruction.

They are evidence of the captured interface only; the local Python adapter remains disabled by default and requires a user-created, authenticated Webhook Trigger before delivery is enabled.

| Manus workflow view | Screenshot |
|---|---|
| Updates received | <img src="screenshots/m1_manus_updates.png" alt="Manus Updates showing E-Commerce DataOps event summaries" width="800"> |
| Update details and event envelope | <img src="screenshots/m2_manus_update_details.png" alt="Manus event details showing pipeline, data quality, KPI, and automation events" width="500"> |
| Manage trigger and safety instruction | <img src="screenshots/m3_manus_manage_triggers.png" alt="Manus Manage view showing the active E-Commerce DataOps event trigger" width="500"> |

### Streamlit App demo

The public Streamlit Community Cloud demo is available at:

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://ecommerce-dataops-automation.streamlit.app)


<img src="screenshots/s1_streamlit_app.png" alt="Executive Overview" width="1000">

The hosted app uses the committed synthetic CSV reports in `outputs/`.

The local SQLite database is intentionally not committed; when it is absent, the sidebar explains that CSV reports are being used.

The dashboard does not run ETL or persist writes in the hosted environment, and Community Cloud storage is not durable business storage.

See the [deployment guide](docs/setup_guide.md) and [Streamlit Community Cloud documentation](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy).


## Technical design

### Project structure

```text
ecommerce-dataops-automation/
├── .github/workflows/tests.yml
├── .python-version
├── .env.example
├── .gitignore
├── app.py
├── pyproject.toml
├── uv.lock
├── requirements.txt
├── LICENSE
├── pytest.ini
├── README.md
├── CONTRIBUTING.md
├── data/
│   └── synthetic/
│       ├── clean_reference/
│       ├── corrupted_demo/
│       ├── README.md
│       ├── data_quality_issues.md
│       └── generation_manifest.json
├── docs/
│   ├── automation/
│   ├── architecture.md
│   ├── benchmark_results.json
│   ├── dashboard_checks.json
│   ├── performance.md
│   ├── source_mapping.md
│   ├── data_dictionary.md
│   ├── data_quality_rules.md
│   ├── kpi_definitions.md
│   ├── project_limitations.md
│   ├── project_requirements.md
│   ├── release_checklist.md
│   └── setup_guide.md
├── integrations/
│   ├── github-actions/tests.yml
│   └── n8n/
├── outputs/
├── scripts/
│   ├── benchmark_pipeline.py
│   ├── generate_synthetic_data.py
│   ├── run_automation.py
│   └── run_pipeline.py
├── screenshots/
│   ├── .gitkeep
│   └── *.png
├── src/ecommerce_dataops/
│   ├── automation/
│   │   ├── ai/
│   │   ├── providers/
│   │   └── ...
│   ├── attribution.py
│   ├── dashboard.py
│   ├── dashboard_charts.py
│   ├── dashboard_data.py
│   ├── data_cleaner.py
│   ├── data_generator.py
│   ├── data_loader.py
│   ├── data_quality.py
│   ├── database.py
│   ├── pipeline.py
│   ├── schema_validator.py
│   └── transformations.py
└── tests/
    ├── README.md
    ├── conftest.py
    └── test_*.py
```

### Synthetic inputs

All records and identifiers are synthetic. The default generator seed is `20261227`; the clean-reference and corrupted-demo variants use the same source row counts.

| Input | Grain | Rows | Key relationship |
|---|---|---:|---|
| `sales.csv` | One order line | 1,500 | `order_line_id`; references customer and product |
| `customers.csv` | One customer | 400 | `customer_id` |
| `products.csv` | One product | 60 | `product_id` |
| `marketing.csv` | One campaign/activity date | 180 | (`campaign_id`, `activity_date`) |

### KPI semantics

Sales measures use accepted completed order lines. Net merchandise sales are `Σ(quantity × unit_price) − Σ(discount_amount)`; tax and shipping are separate.

Completed orders are distinct `order_id` values; average order value is net merchandise sales divided by completed orders.

Estimated COGS uses the same-run product catalog's current `unit_cost`, so estimated gross profit is not historical or accounting profit.

Marketing CTR, click-to-conversion rate, cost per click, and cost per conversion use source-reported totals.

The pipeline checks platform-reported revenue against completed orders by order ID, business date, currency, and exact net value. It excludes duplicate claims and orders with rejected lines from verified revenue.

Zero denominators are unavailable, not zero.

See [KPI definitions](docs/kpi_definitions.md) and [data quality rules](docs/data_quality_rules.md).

### What the verification shows

In the seeded demonstration with deliberate errors, the accepted campaigns reported **USD 25,766.92**.

The pipeline matched **USD 21,385.96** to 230 unique completed orders. The remaining **USD 4,380.96** could not be verified: 29 claims had incomplete sales and 12 lacked an accepted order.

Download `marketing_reconciliation.csv` from Data Export to inspect each decision. Matched amounts are already in net sales. A match does not prove an ad caused a purchase.

For a different export, use the [field mapping](docs/source_mapping.md).

If the source has no order evidence, keep `order_claims` blank: reported revenue stays unverified.

In three [local trials per workload](docs/performance.md), median ETL time was **11.59 seconds for 21,400 rows** and **58.39 seconds for 107,000 rows** across four synthetic files. The larger batch missed the 30-second target.

These tests cover neither live connectors nor hosted capacity.

### Local automation

The workflow runner reads published snapshots and writes JSON/Markdown outputs under `outputs/automation/<run_id>/`:

```bash
uv run --python 3.14.6 python scripts/run_automation.py --workflow daily_business_intelligence

uv run --python 3.14.6 python scripts/run_automation.py --workflow data_quality_investigation

uv run --python 3.14.6 python scripts/run_automation.py --workflow marketing_performance

uv run --python 3.14.6 python scripts/run_automation.py --workflow weekly_executive_insights

uv run --python 3.14.6 python scripts/run_automation.py --workflow pull_request_review --diff-path /path/to/change.diff

uv run --python 3.14.6 python scripts/run_automation.py --replay-pending
```

The workflows use deterministic calculations and templates.

They do not infer causes or invent outcomes.

Daily BI compares the latest date only with the immediately preceding calendar date when present.

The static diff workflow does not connect to GitHub, post comments, approve, or merge.

Outgoing webhooks are disabled unless `WEBHOOK_ENABLED=true` and a provider is explicitly selected.

Events contain aggregate counts/metrics and safe relative paths, not raw records or customer fields.

HTTPS, configured authentication, bounded retries, and receiver-side event-ID deduplication are required.

No inbound API is implemented.

The optional AI adapter is inert unless a caller explicitly provides an HTTPS endpoint, key, and injected transport; workflow reports do not call it.

See [automation status](docs/automation/overview.md), [event contract](docs/automation/events.md), [local automation](docs/automation/local_automation.md), [Manus setup](docs/automation/manus_setup.md), [Manus prompt templates](docs/automation/manus_prompts.md), [n8n setup](docs/automation/n8n_setup.md), and [security notes](docs/automation/security.md).


## Installation

The project supports **Python 3.14.6**, managed through `uv`.

`.python-version` pins the interpreter and `pyproject.toml` rejects other Python minor versions.

`uv.lock` is the reproducible dependency lock; `requirements.txt` remains a pinned compatibility list.

Install [uv using the official instructions](https://docs.astral.sh/uv/getting-started/installation/).

No separate Python installation is required: the commands below [install Python 3.14.6 through uv](https://docs.astral.sh/uv/guides/install-python/) and synchronize the locked dependencies.

[Git installation](https://git-scm.com/install/) is optional for local version control; it is not required to extract or run the project.

After cloning the repository or extracting the ZIP file, keep hidden files, including `.github/`. The `ecommerce-dataops-automation/` folder contains the full runnable project and its documentation.

With `uv` installed, run one command from the folder containing `pyproject.toml`:

**macOS/Linux**

```bash
uv python install 3.14.6 && uv sync --python 3.14.6 --locked --group dev
```

**Windows PowerShell**

```powershell
uv python install 3.14.6; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; uv sync --python 3.14.6 --locked --group dev
```

Detailed setup, fixture selection, PowerShell commands, troubleshooting, and deployment constraints are in the [setup guide](docs/setup_guide.md).


## Generate fixtures and run the pipeline

From the repository root, generate the fixtures and copy one complete corrupted-demo set:

```bash
uv run --python 3.14.6 python scripts/generate_synthetic_data.py
mkdir -p data/raw
cp data/synthetic/corrupted_demo/sales.csv data/raw/sales.csv
cp data/synthetic/corrupted_demo/customers.csv data/raw/customers.csv
cp data/synthetic/corrupted_demo/products.csv data/raw/products.csv
cp data/synthetic/corrupted_demo/marketing.csv data/raw/marketing.csv
uv run --python 3.14.6 python scripts/run_pipeline.py \
  --raw-dir data/raw \
  --output-dir outputs \
  --db-path data/ecommerce_dataops_automation.sqlite3 \
  --archive-dir data/raw_archive
```

Start the dashboard:

```bash
uv run --python 3.14.6 streamlit run app.py
```

The pipeline publishes a run-scoped snapshot under `outputs/runs/<run_id>/`, compatibility CSV exports under `outputs/`, and SQLite data at the selected database path.

Original input bytes are archived under `data/raw_archive/<run_id>/`.

The CLI writes aggregate-only lifecycle events to `outputs/automation/automation.sqlite3`; disable optional journaling with `--no-automation-events`.

Calling `run_pipeline()` directly does not emit events.

For a clean run, copy all four files from `data/synthetic/clean_reference/` instead. Do not mix input variants in one run. Raw inputs, raw archives, SQLite files, local snapshots, and archive bundles are excluded from Git.


## Tests and local CI

Run tests and checks in the uv-managed Python 3.14.6 environment:

```bash
uv run --python 3.14.6 python -m pytest -q
uv run --python 3.14.6 python -m compileall -q .
uv pip check --python .venv/bin/python
```

On Windows PowerShell, use `uv pip check --python .venv\Scripts\python.exe`.

The tests use synthetic records and local mocked webhooks only.

See [`tests/README.md`](tests/README.md) for coverage and observed results.

`.github/workflows/tests.yml` installs Python 3.14.6 with uv and runs the same checks on GitHub.

Keep generated compatibility exports aligned with the seeded fixtures; otherwise dashboard regression assertions can fail even when the source code is unchanged.


## Limitations

This is a public, single-user synthetic-data demonstration, not a production-ready service.

It has no browser upload UI, persisted typed staging table, dedicated SQLite issue table, analytical SQL views, historical run selector, currency conversion, causal attribution modeling, authentication, durable hosting, or production-scale benchmark.

Manus webhook delivery and n8n integration require separate user configuration and verification. Do not use real business data without a separate security/privacy review.

The repository includes an MIT License. Review the copyright attribution before publication; see [`LICENSE`](LICENSE).


## Project documentation

- [Architecture](docs/architecture.md)
- [Data dictionary](docs/data_dictionary.md)
- [Data quality rules](docs/data_quality_rules.md)
- [KPI definitions](docs/kpi_definitions.md)
- [Setup and deployment](docs/setup_guide.md)
- [Automation](docs/automation/overview.md)
- [Source field mapping](docs/source_mapping.md)
- [Measured pipeline performance](docs/performance.md)
- [Release checklist](docs/release_checklist.md)
- [Project limitations](docs/project_limitations.md)
- [Synthetic data guide](data/synthetic/README.md)
- [Implemented project scope](docs/project_requirements.md)
- [Test evidence](tests/README.md)
