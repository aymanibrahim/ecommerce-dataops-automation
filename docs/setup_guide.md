# E-Commerce DataOps & AI Automation Platform — Setup and Deployment

All project commands use the uv-managed **Python 3.14.6** interpreter. The version is pinned in `.python-version` and constrained in `pyproject.toml`; `uv.lock` is the dependency source of truth. All supplied records are synthetic. Do not use client or customer data.

## Extract the project

If you cloned the repository, open `ecommerce-dataops-automation/` and continue to [Prerequisites](#prerequisites). If you downloaded the ZIP, run the command for your operating system from the directory containing the ZIP file.

**macOS/Linux**

```bash
unzip ecommerce-dataops-automation.zip -d ecommerce-dataops-automation && cd ecommerce-dataops-automation
```

**Windows PowerShell**

```powershell
Expand-Archive -Path ecommerce-dataops-automation.zip -DestinationPath ecommerce-dataops-automation; Set-Location ecommerce-dataops-automation
```

You should now see `app.py`, `pyproject.toml` and `src/` in the `ecommerce-dataops-automation` working directory. Preserve `.github/` and other dotfiles. Avoid copying with `*`, which can omit hidden files.

## Prerequisites

Install [uv using its official installation instructions](https://docs.astral.sh/uv/getting-started/installation/) for your operating system. Follow the [official uv Python installation guide](https://docs.astral.sh/uv/guides/install-python/) to install the project's exact Python 3.14.6 interpreter with `uv python install 3.14.6`; no separate Python installation is required. [Git](https://git-scm.com/install/) is optional for local version control and is not required to run the extracted project. Linux extraction commands require `unzip`; install it with your distribution's package manager if unavailable.

From the project root, the commands below install the pinned interpreter, create `.venv`, and install the locked runtime and development dependencies.

### One-line setup

**macOS/Linux**

```bash
uv python install 3.14.6 && uv sync --python 3.14.6 --locked --group dev
```

**Windows PowerShell**

```powershell
uv python install 3.14.6; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; uv sync --python 3.14.6 --locked --group dev
```

### Detailed setup and verification

```bash
uv python install 3.14.6
uv sync --python 3.14.6 --locked --group dev
uv run --python 3.14.6 python --version
uv run --python 3.14.6 python -c "import sys; assert sys.version_info[:3] == (3, 14, 6), sys.version"
uv pip check --python .venv/bin/python
```

On Windows PowerShell, use `uv pip check --python .venv\Scripts\python.exe`. `requirements.txt` mirrors direct dependencies for compatibility with tools that require that file. Use `uv sync --locked` for the reproducible project installation.

## Generate and select synthetic inputs

Generate clean-reference and corrupted-demo variants with the fixed default seed, `20261227`:

```bash
uv run --python 3.14.6 python scripts/generate_synthetic_data.py
mkdir -p data/raw
cp data/synthetic/corrupted_demo/sales.csv data/raw/sales.csv
cp data/synthetic/corrupted_demo/customers.csv data/raw/customers.csv
cp data/synthetic/corrupted_demo/products.csv data/raw/products.csv
cp data/synthetic/corrupted_demo/marketing.csv data/raw/marketing.csv
```

For a clean run, copy all four CSV files from `data/synthetic/clean_reference/` instead. Do not mix variants in a run. The generator writes a manifest and an issue inventory; the corrupted demonstration contains intentional quality findings.

```bash
uv run --python 3.14.6 python scripts/generate_synthetic_data.py
Synthetic dataset generation: PASS (seed=20261227)
Output directory: /path/to/rootdir/data/synthetic
Clean-reference rows:
  sales.csv: 1500
  customers.csv: 400
  products.csv: 60
  marketing.csv: 180
Corrupted-demo rows: same row counts as clean reference; no rows removed
Direct corruption operations: 28
Audited quality findings: 142
Loadable sales lines after documented findings: 1373
Inventory: /path/to/rootdir/data/synthetic/data_quality_issues.md
Machine-readable inventory: /path/to/rootdir/data/synthetic/corrupted_demo/data_quality_issues.csv
Manifest: /path/to/rootdir/data/synthetic/generation_manifest.json
```

Windows PowerShell equivalent for the corrupted demonstration:

```powershell
uv run --python 3.14.6 python scripts/generate_synthetic_data.py
New-Item -ItemType Directory -Force data/raw | Out-Null
Copy-Item data/synthetic/corrupted_demo/sales.csv data/raw/sales.csv
Copy-Item data/synthetic/corrupted_demo/customers.csv data/raw/customers.csv
Copy-Item data/synthetic/corrupted_demo/products.csv data/raw/products.csv
Copy-Item data/synthetic/corrupted_demo/marketing.csv data/raw/marketing.csv
```

## Run the ETL pipeline

```bash
uv run --python 3.14.6 python scripts/run_pipeline.py \
  --raw-dir data/raw \
  --output-dir outputs \
  --db-path data/ecommerce_dataops_automation.sqlite3 \
  --archive-dir data/raw_archive
```

The CLI prints the run ID, observed source/accepted/rejected counts, findings, database counts, report paths, and reconciliation totals. The exact input bytes are archived under `data/raw_archive/<run_id>/`. The run-scoped report snapshot is written to `outputs/runs/<run_id>/`; flat compatibility CSV exports are refreshed under `outputs/`.

The CLI adds best-effort lifecycle events to `outputs/automation/automation.sqlite3`. The bridge does not change core KPI calculations. Disable optional CLI journaling with `--no-automation-events`. Calling `run_pipeline()` directly has no automation side effect.

```bash
2026-12-28 12:57:36,675 INFO dataops.pipeline: Loading four input CSVs from /path/to/rootdir/data/raw
2026-12-28 12:57:36,790 INFO dataops.pipeline: Run run_06d9f600c616225323ba: archived exact inputs to /path/to/rootdir/data/raw_archive/run_06d9f600c616225323ba
2026-12-28 12:57:43,547 INFO dataops.pipeline: Pipeline completed: run_06d9f600c616225323ba; rejected rows=134
{
  "accepted_rows": {
    "customers": 400,
    "marketing": 177,
    "products": 56,
    "sales": 1373
  },
  "database_counts": {
    "analytics_results": 2105,
    "clean_customers": 400,
    "clean_marketing": 177,
    "clean_products": 56,
    "clean_sales": 1373,
    "raw_records": 2140,
    "rejected_records": 134,
    "source_files": 4
  },
  "database_path": "/path/to/rootdir/data/ecommerce_dataops_automation.sqlite3",
  "input_hash": "06d9f600c616225323ba8b7956a9b727267c5b29ad7ff35ce7926cf6c7f5ea12",
  "issue_count": 142,
  "reconciliation_cents": {
    "completed_orders": 699,
    "discounts": 234254,
    "estimated_cogs": 3497545,
    "estimated_gross_profit": 3200542,
    "gross_sales": 6932341,
    "marketing_attributed_revenue": 2576692,
    "marketing_spend": 17200382,
    "marketing_unverified_revenue": 438096,
    "marketing_verified_revenue": 2138596,
    "net_sales": 6698087,
    "shipping_charged": 152915,
    "tax_collected": 347294,
    "units_sold": 1749
  },
  "rejected_rows": {
    "customers": 0,
    "marketing": 3,
    "products": 4,
    "sales": 127
  },
  "report_paths": {
    "category_performance.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/category_performance.csv",
    "channel_performance.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/channel_performance.csv",
    "cleaned_customers.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/cleaned_customers.csv",
    "cleaned_marketing.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/cleaned_marketing.csv",
    "cleaned_products.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/cleaned_products.csv",
    "cleaned_sales.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/cleaned_sales.csv",
    "daily_sales.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/daily_sales.csv",
    "marketing_performance.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/marketing_performance.csv",
    "marketing_reconciliation.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/marketing_reconciliation.csv",
    "product_performance.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/product_performance.csv",
    "quality_report.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/quality_report.csv",
    "rejected_records.csv": "/path/to/rootdir/outputs/runs/run_06d9f600c616225323ba/rejected_records.csv"
  },
  "run_id": "run_06d9f600c616225323ba",
  "source_rows": {
    "customers": 400,
    "marketing": 180,
    "products": 60,
    "sales": 1500
  },
  "status": "published_with_rejections",
  "warning_count": 7
}
```

## Start the dashboard

```bash
uv run --python 3.14.6 streamlit run app.py
```

Open the local URL printed by Streamlit. The five sections are Executive Overview, Sales Analytics, Marketing Analytics, Data Quality, and Data Export. The dashboard reads pipeline CSV exports and uses SQLite run metadata to select a matching snapshot. If the SQLite file is absent, it displays a neutral informational note and uses the flat CSV exports; this is expected on Streamlit Community Cloud, where the local database is not committed. A genuine SQLite read error remains a warning, while the CSV reports stay available. The dashboard is read-only; it does not accept uploads, launch ETL, or persist edits.

The sidebar shows global filters.

Optional path overrides on macOS/Linux:

```bash
DATAOPS_OUTPUT_DIR=/path/to/outputs \
DATAOPS_DATABASE_PATH=/path/to/ecommerce_dataops_automation.sqlite3 \
uv run --python 3.14.6 streamlit run app.py
```

PowerShell:

```powershell
$env:DATAOPS_OUTPUT_DIR = "C:\path\to\outputs"
$env:DATAOPS_DATABASE_PATH = "C:\path\to\ecommerce_dataops_automation.sqlite3"
uv run --python 3.14.6 streamlit run app.py
```

## Run deterministic automation workflows

```bash
uv run --python 3.14.6 python scripts/run_automation.py --workflow daily_business_intelligence
uv run --python 3.14.6 python scripts/run_automation.py --workflow data_quality_investigation
uv run --python 3.14.6 python scripts/run_automation.py --workflow marketing_performance
uv run --python 3.14.6 python scripts/run_automation.py --workflow weekly_executive_insights
uv run --python 3.14.6 python scripts/run_automation.py --workflow pull_request_review --diff-path /path/to/change.diff
```

```bash
uv run --python 3.14.6 python scripts/run_automation.py --workflow daily_business_intelligence

{
  "event_deliveries": {
    "automation.completed": {
      "attempts": 0,
      "delivered": true,
      "duplicate": false,
      "error_code": null,
      "status_code": null
    },
    "kpi.report_generated": {
      "attempts": 0,
      "delivered": true,
      "duplicate": false,
      "error_code": null,
      "status_code": null
    }
  },
  "paths": {
    "json": "/path/to/rootdir/outputs/automation/run_06d9f600c616225323ba/daily_business_report.json",
    "markdown": "/path/to/rootdir/outputs/automation/run_06d9f600c616225323ba/daily_business_report.md"
  },
  "report": {
    "facts": {
      "comparator_day": "2026-06-29",
      "comparison_basis": "latest available sales date versus immediately preceding calendar date",
      "completed_orders_change": -10,
      "latest_day": {
        "completed_orders": 2,
        "date": "2026-06-30",
        "net_sales_cents": 30853,
        "units_sold": 7
      },
      "net_sales_change_cents": -64906,
      "net_sales_change_pct": -67.78
    },
    "generated_at": "2026-12-28T11:23:03Z",
    "hypotheses": [],
    "run_id": "run_06d9f600c616225323ba",
    "scope": "Uses the published daily_sales.csv; absent calendar dates are not treated as zero sales.",
    "workflow": "daily_business_intelligence"
  },
  "run_id": "run_06d9f600c616225323ba",
  "workflow": "daily_business_intelligence"
}
```

Workflow outputs are saved as JSON and Markdown under `outputs/automation/<run_id>/`. The pull-request workflow scans only the supplied diff; it does not connect to GitHub, post comments, approve, or merge. The workflow runner uses SQLite metadata to select the latest published snapshot when possible. Supply `--run-id` to choose a specific snapshot. Retry pending events manually after confirming the destination:

```bash
uv run --python 3.14.6 python scripts/run_automation.py --replay-pending
```

## Optional webhook configuration

Local use requires no external service. To prepare a webhook, copy `.env.example` to `.env`, fill in a user-created HTTPS endpoint and authentication value, and export the values to the process environment. The application does not automatically load `.env`; keep the file private and never commit it.

Set `AUTOMATION_PROVIDER=manus` or `n8n`, set `WEBHOOK_ENABLED=true`, then configure the URL, authentication header/value, and bounded timeout/retry settings. See [Manus setup](automation/manus_setup.md), [n8n setup](automation/n8n_setup.md), [events](automation/events.md), and [security](automation/security.md). The repository includes captured synthetic Manus UI evidence, but each external provider still requires account-specific configuration and verification. Templates are under `integrations/n8n/` and remain inactive.

## Tests and development checks

```bash
uv run --python 3.14.6 python -m pytest -q
uv run --python 3.14.6 python -m compileall -q .
uv pip check --python .venv/bin/python
```

Run the commands from the repository root after `uv sync`. `pytest.ini` configures discovery and imports from `src/`. Dashboard AppTests require Streamlit, which is included in the locked project dependencies. See [`tests/README.md`](../tests/README.md) for coverage and the latest observed results. The GitHub Actions workflow uses the same pinned interpreter and uv lock and runs these checks remotely; generated compatibility exports must remain aligned with the seeded fixtures.

## Troubleshooting

- **Missing input file:** confirm that all four expected names are present in `data/raw/`.
- **Missing required column or duplicate header:** use the input contract; structural schema errors stop the run rather than guessing.
- **Missing dependency:** from the project root, run `uv sync --python 3.14.6 --locked --group dev` and then retry using `uv run --python 3.14.6 ...`.
- **Import error:** confirm that `.venv` is synchronized from `uv.lock`; run tests via `uv run` from the project root.
- **Rejected rows:** inspect `outputs/quality_report.csv` and `outputs/rejected_records.csv` for source row numbers and rule codes.
- **Dashboard reports missing exports:** run the ETL with `uv run --python 3.14.6 python scripts/run_pipeline.py` using the selected fixture set.
- **SQLite file is absent on Community Cloud:** this is expected. The sidebar shows an informational note and the dashboard reads the committed CSV reports in `outputs/`; no ETL run or SQLite setup is needed for the hosted demo. For a local pipeline run, use the ETL command above if you need SQLite run metadata.
- **Webhook delivery is pending:** verify provider, enablement, HTTPS URL, auth header, and private credential. Never print or share the credential. Replay only after verifying the destination.
- **Unexpected currency totals:** inspect accepted currency codes and the policy in [data quality rules](data_quality_rules.md). Currency conversion is not implemented.

## Streamlit Community Cloud deployment

The public Streamlit Community Cloud app is available at [ecommerce-dataops-automation.streamlit.app](https://ecommerce-dataops-automation.streamlit.app/). It uses repository `aymanibrahim/ecommerce-dataops-automation`, branch `main`, and root entrypoint `app.py`.

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://ecommerce-dataops-automation.streamlit.app)

The project pins local development to Python 3.14.6 and Community Cloud should be configured for Python 3.14. The Cloud selector chooses a minor version and may not guarantee the exact 3.14.6 patch; check the build logs if the patch-level runtime matters. `uv.lock` is the committed dependency lock used for Cloud builds. No Cloud secrets are required. The hosted app reads synthetic CSV files committed under `outputs/`; the missing local SQLite database is expected and is handled as an informational CSV fallback. Do not rely on the hosted filesystem for durable database or report storage.

For current platform behavior, see the official [Community Cloud deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy), [dependency configuration](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies), and [Python-version guidance](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/upgrade-python).

Do not deploy real business data without a separate security, privacy, retention, persistence, and access review.
