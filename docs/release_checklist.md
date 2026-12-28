# E-Commerce DataOps & AI Automation Platform — Release Checklist

## Current release state

The public GitHub repository is [aymanibrahim/ecommerce-dataops-automation](https://github.com/aymanibrahim/ecommerce-dataops-automation). The public Streamlit Community Cloud demo is [ecommerce-dataops-automation.streamlit.app](https://ecommerce-dataops-automation.streamlit.app/). The screenshot commit `63afe33` is already on the existing `main` branch. This follow-up is prepared locally on that same clone; creating another repository is unnecessary.

The project uses synthetic data only and pins local development to uv-managed Python 3.14.6. Community Cloud selects Python 3.14; the exact hosted patch version has not been independently verified. GitHub Actions has completed a remote run: the screenshot commit `63afe33` failed in the test step because tracked generated outputs changed the expected advertising expenditure; the follow-up restores the seeded exports before creating the Manus automation documentation commit.

## Verified local quality gates

- [x] Synthetic source data, identifiers, generator seed, and intentional quality issues are documented.
- [x] The pipeline preserves raw inputs and rejected-row lineage.
- [x] `.python-version` pins 3.14.6, `pyproject.toml` constrains the supported Python minor, and `uv.lock` records resolved dependencies.
- [x] The seeded synthetic fixture contains 2,140 source rows; the prior local test evidence records 2,006 accepted and 134 rejected rows, with 142 issue findings.
- [x] The dashboard displays synthetic marketing expenditure as `USD 172,003.82` and provides the marketing reconciliation download.
- [x] A missing SQLite file is a supported CSV-only mode: the UI presents an informational note without exposing the mounted filesystem path or asking visitors to rerun ETL.
- [x] Full suite: 94 passed in 14.07 seconds under CPython 3.14.6; `compileall` succeeded; `uv pip check` reported 39 compatible packages. Results are recorded in `tests/README.md`.

## Repository and commit checks

- [x] Confirm the existing public repository and `main` branch rather than initializing a new history.
- [x] Use a clone of the existing remote; no new repository is being created.
- [x] Review `git status --short`, `git diff --cached --check`, and the staged file list before committing.
- [x] Confirm the staged changes contain only application code, tests, and documentation; no secrets, raw runtime inputs, local SQLite databases, caches, run snapshots, or ZIP bundles are included.
- [x] Commit the tested fallback correction locally with the requested message: `Handel database warning`.
- [x] Keep this change unpushed; a push was not requested.

## Streamlit Community Cloud

The public app URL responds to a basic page request. The deployment uses the public repository, branch `main`, root entrypoint `app.py`, and committed synthetic reports under `outputs/`. The local SQLite database is ignored and absent in Cloud; the dashboard should use CSV fallback and show an informational note. Cloud storage is not durable business storage.

- [x] Confirm the app URL and repository/entrypoint coordinates.
- [x] Document the expected CSV-only behavior when SQLite is absent.
- [ ] Verify all five tabs, filters, charts, and downloads in the hosted browser after the code change is pushed.
- [ ] Check Community Cloud build logs for the exact hosted Python patch version if strict 3.14.6 patch-level compliance is required.
- [ ] Never deploy real customer or business data without a separate privacy, access, retention, and persistence review.

The project is a synthetic portfolio demonstration, not a production-ready service. Account-specific Manus/n8n delivery, hosted interaction after the follow-up change, and durable storage remain outside the checks above. The repository now includes captured synthetic Manus screenshots as documentation evidence.
