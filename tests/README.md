# Test suite

From the project root, install the locked environment and run tests/checks with uv-managed Python 3.14.6:

```bash
uv sync --python 3.14.6 --locked --group dev
uv run --python 3.14.6 python -m pytest -q
uv run --python 3.14.6 python -m compileall -q .
uv pip check --python .venv/bin/python
```

For Windows PowerShell, use `uv pip check --python .venv\Scripts\python.exe`. Tests use deterministic synthetic data and local mocked webhook receivers only; they do not require Manus, n8n, an external LLM, or a paid API.

## Coverage

- `test_pipeline.py` — required files/schemas, quality lineage, raw/archive preservation, output generation, reconciliation, and repeatable runs.
- `test_quality_comprehensive.py`, `test_business_rule_quality.py`, and `test_currency_policy.py` — CSV parsing, duplicate/missing values, invalid dates/numbers/money, foreign keys, business rules, normalization, and currency policy.
- `test_attribution.py` — order evidence, net line sums, incomplete sales, refunds, duplicate claims, date and currency mismatches, invalid totals, mixed outcomes, SQLite persistence and aggregate-only automation.
- `test_transformations_qa.py` — exact-cent gross/net sales, COGS, gross profit, completed-order aggregation, reconciliation, empty datasets, and zero denominators.
- `test_database_exports_qa.py`, `test_run_snapshot_publication.py`, and `test_run_snapshot_failure.py` — SQLite constraints, output lineage, staged publication, and failure behavior.
- `test_dashboard.py` and `test_dashboard_review.py` — Streamlit AppTest, filters, downloads, missing database, empty exports, unavailable ratios, and CSV fallback behavior. The missing-database test asserts that the sidebar uses a neutral note without exposing a mounted path or suggesting an ETL rerun. The Marketing Analytics regression asserts that current synthetic advertising spend is rendered as `USD 172,003.82` and that the app emits no conflicting ECharts accessible-name warning.
- `test_dashboard_charts.py` — ECharts option builders, orientations, accessible descriptions, zoom, empty values, and missing columns.
- `test_automation_events.py`, `test_automation_delivery.py`, and `test_automation_scheduler.py` — event schema/serialization, payload whitelists, outbox idempotency/replay, mocked HTTP authentication, retries, timeouts, and scheduler adapter behavior.
- `test_automation_ai.py` — deterministic provider behavior, explicit injected LLM transport, and aggregate-only input restrictions.
- `test_automation_provider_fallback.py` — provider exception redaction and replayable outbox state.
- `test_automation_workflows.py` — all five deterministic workflows, comparator and denominator behavior, output files, static diff review, and privacy redaction.
- `test_pipeline_events.py` — provider selection, lifecycle journaling, aggregate-only payloads, and successful/failed CLI behavior.
- `test_automation_templates.py` — n8n JSON validity, inactive templates/placeholders, event/run-ID checks, and the locked uv/Python CI contract.
- `test_documentation_contract.py` and regression modules — documentation contracts and pipeline/dashboard edge cases.

## Verification on 2026-12-28

After the CSV-fallback update on 2026-12-28, the final full local suite passed **94 tests** in 14.07 seconds under CPython 3.14.6. `compileall` completed without errors and `uv pip check` reported 39 installed packages compatible. GitHub Actions then ran the screenshot commit `63afe33` and failed one dashboard assertion because tracked generated outputs changed advertising expenditure from the seeded `USD 172,003.82` to `USD 175,107.64`; the follow-up restores the reproducible exports. The portable template must match whenever the workflow is present.

For the seeded data, Streamlit AppTest checks advertising expenditure (USD 172,003.82), all three marketing revenue figures, the ledger download, filter behavior and absence of the duplicate ECharts accessible-name warning. The corrupted inputs produced 2,006 accepted rows and 134 rejections out of 2,140 rows, with 142 findings. An independent SQLite join matched 230 distinct orders and 2,138,596 cents. A repeated CLI run produced identical CSV exports. The five local workflows each wrote JSON and Markdown; the pipeline outbox contained four events.

## Dashboard layout checks

AppTest verifies that the filters remain available without the run status or run ID in the sidebar, and that metric styling survives a filter change. AppTest cannot measure browser layout. A separate local Chromium run checked Executive Overview, Marketing Analytics and Data Quality in light and dark mode using the published synthetic snapshot.

The [browser results](../docs/dashboard_checks.json) cover 390, 800, 900, 1024, 1152, 1280 and 1440 CSS pixels. The sidebar was open at every width except 390. Across 42 tab/theme/width combinations, all 350 displayed KPI values fit on one line within their cards. The lowest measured value-to-background contrast was 12.8:1. This is a check of the metric values, not a full accessibility audit. In the JSON, `open` is the sidebar state, `bad` counts failed value checks and `spend` records the marketing card details. Changing the sales channel filter in each theme changed net sales while leaving the full advertising amount visible.

See the [benchmark](../docs/performance.md) for separate timing results. These tests are local. They do not verify remote CI, external provider execution, full interactive behavior of the hosted app, or durable hosting persistence. The public Streamlit URL is documented in the [README](../README.md).
