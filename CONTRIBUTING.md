# Contributing to E-Commerce DataOps & AI Automation Platform

This is a synthetic-data project for e-commerce data integration. Contributions should preserve reproducibility, explain limitations, and avoid unnecessary services or dependencies.

## Before making a change

1. Read the [README](README.md), [architecture](docs/architecture.md), [automation overview](docs/automation/overview.md), [data dictionary](docs/data_dictionary.md), [quality rules](docs/data_quality_rules.md), and [KPI definitions](docs/kpi_definitions.md).
2. Inspect the current implementation before changing interfaces. Distinguish implemented, prepared, untested, and deferred behavior.
3. Use synthetic data only in code, tests, screenshots, issues, pull requests, and examples. Do not submit client extracts, personal data, credentials, private databases, raw archives, or logs.
4. Keep the ETL provider-independent. Local pipeline execution must not depend on Manus, n8n, webhooks, or an LLM.
5. Prefer focused changes. Avoid paid services, new dependencies, client-specific assumptions, or broad rewrites without a documented reason.

## Development setup

The supported interpreter is **Python 3.14.6**, installed and managed through uv. From the repository root:

```bash
uv python install 3.14.6
uv sync --python 3.14.6 --locked --group dev
uv run --python 3.14.6 python --version
```

Generate synthetic fixtures and run the pipeline using commands in the [setup guide](docs/setup_guide.md). The generator creates clean-reference and corrupted-demo variants only.

## Engineering expectations

- Preserve raw inputs and source-row lineage. Never silently drop invalid records.
- Keep raw, accepted, rejected, and transformed outputs distinguishable.
- Use explicit quality dispositions and stable rule codes. Test warning and rejection behavior.
- Keep money in integer minor units or `Decimal` until display. Document rounding and denominators.
- Reconcile aggregates to accepted source rows. Keep campaign-attributed revenue separate from sales revenue.
- Handle missing files, empty data, and zero denominators explicitly.
- Keep event payloads aggregate-only. Do not send raw/customer records or secrets to external providers.
- Keep webhook delivery disabled by default, use HTTPS, preserve stable event IDs, and document receiver-side deduplication requirements.
- Do not add a dependency without explaining why the standard library or current stack is insufficient.

## Tests and checks

Run the full test, compilation, and dependency checks before opening a pull request:

```bash
uv run --python 3.14.6 python -m pytest -q
uv run --python 3.14.6 python -m compileall -q .
uv pip check --python .venv/bin/python
```

On Windows PowerShell, use `uv pip check --python .venv\Scripts\python.exe`. `pytest.ini` configures test discovery and imports from `src/`. The installable project package is `src/ecommerce_dataops/`; automation and its AI boundary are nested under `src/ecommerce_dataops/automation/`. Keep command launchers in `scripts/` and n8n assets in `integrations/n8n/`. Run project commands through uv from the repository root.

Unit tests must not call real Manus, n8n, or LLM services. Use synthetic data and mocked/local webhook servers. Report actual commands and observed results; do not claim checks that were not executed.

## Documentation and generated outputs

Update the relevant `docs/` file when changing an input contract, quality rule, table, output, KPI, event schema, setup command, or limitation. Keep root-level references linked to canonical documentation. Generated run snapshots and local databases/inputs are not contribution artifacts. Only the checked-in synthetic CSV exports explicitly allow-listed in `.gitignore` may remain under `outputs/`.

Capture screenshots from the actual local dashboard with synthetic data. Inspect visible tables and charts for personal information, secrets, and identifiers before including images.

## Pull-request checklist

- [ ] The change has a clear scope and explains user-visible impact.
- [ ] Tests cover success, failure, empty-data, and boundary cases where applicable.
- [ ] KPI names, definitions, denominators, and units match implementation.
- [ ] Documentation distinguishes implemented from untested/deferred behavior.
- [ ] Fixtures and screenshots are synthetic.
- [ ] No `.env`, secrets, raw inputs, SQLite databases, archives, or logs are included.
- [ ] `git diff --check` and staged-file review are complete.

## License

Contributions are offered under the repository's [MIT License](LICENSE), subject to applicable law and the contributor's right to submit the work.
