# E-Commerce DataOps & AI Automation Platform — Release Checklist

**Local status (2026-12-28):** The runnable application, synthetic fixtures, deterministic workflows, documentation, tests, and CI workflow definition are present. The project requires uv-managed Python 3.14.6. No public repository, commit, push, external integration run, or Streamlit deployment has been created or verified.

## Verified local checks

- [x] README, application title, architecture, setup guide, and case study use the project name and tagline consistently.
- [x] All input datasets and identifiers are synthetic; the generator seed and intentional quality issues are documented.
- [x] Raw input bytes and rejected-record lineage are preserved and reported by the pipeline.
- [x] `.python-version` pins 3.14.6, `pyproject.toml` restricts the supported minor version, and `uv.lock` records the dependency resolution.
- [x] `uv sync --python 3.14.6 --locked --group dev` completed successfully; the interpreter reported Python 3.14.6.
- [x] The complete local suite reported **94 passed, 0 failed**.
- [x] `uv run --python 3.14.6 python -m compileall -q .` completed successfully; `uv pip check --python .venv/bin/python` reported all installed packages compatible.
- [x] The Marketing Analytics AppTest verified the reported, matched and unverified revenue cards, the ledger download, `USD 172,003.82` and no duplicate ECharts accessible-name warning.
- [x] A temporary synthetic CLI smoke run published with status `published_with_rejections`: 2,140 source rows, 2,006 accepted, 134 rejected, 142 issue findings, and reconciled net sales of 6,698,087 cents.
- [x] The five deterministic workflows wrote five JSON and five Markdown outputs; the pipeline outbox contained four event rows.
- [x] External providers default to local/no-send behavior; tests use local mocked webhook receivers.

Detailed coverage and evidence are in [`tests/README.md`](../tests/README.md). These checks establish local behavior only, not production readiness.

## Local repository checks

- [x] Verified that the project includes its documentation, screenshots, synthetic fixtures and GitHub Actions workflow.
- [x] Extracted the project to a clean temporary directory, synchronized the lock with uv/Python 3.14.6, and ran the full suite: **94 passed, 0 failed**. Compilation and dependency checks passed there too.
- [x] Inspected the project archive: no `.env`, local databases, virtual environments, caches, raw runtime inputs/archives, run snapshots, or nested ZIPs were present.
- [x] Captured the three KPI tabs in both themes using synthetic data. [Chromium checks](dashboard_checks.json) covered seven viewport widths, including six with the sidebar expanded.
- [ ] Review the copyright label in `LICENSE` before publication.
- [ ] Review staged files after creating a local Git repository. The current workspace has no Git metadata, so a staged-file review has not been performed.

Before publishing, verify that `.github/workflows/tests.yml` exists in the project root.

## External integrations and CI

- [ ] Import and execute the inactive n8n templates in a target self-hosted instance after reviewing authentication and filesystem/command access.
- [ ] Configure a Manus webhook trigger and test it with synthetic events; confirm receiver-side event-ID deduplication.
- [ ] Run `.github/workflows/tests.yml` on an approved repository. The workflow file has not run remotely.
- [ ] Confirm the GitHub owner and repository slug before creating a public remote.

## Publication gate

Do not create or publish a public repository without explicit approval. Before any approved push:

- [ ] Confirm the owner for `ecommerce-dataops-automation`.
- [ ] Initialize Git locally and inspect `git status --short`, `git diff --cached --check`, and `git diff --cached --name-only`.
- [ ] Stage only source code, documentation, tests, workflow templates, synthetic fixtures, and required synthetic CSV outputs.
- [ ] Confirm that `.env`, real credentials, raw runtime inputs, raw archives, SQLite databases, caches, generated run directories, and ZIP bundles are absent from the staged changes.
- [ ] Create and verify the public repository only after approval; then verify the repository URL and published file list.

Suggested commit message (not created): `release: E-Commerce DataOps & AI Automation Platform`.

## Streamlit hosting gate

Deployment has not been performed and no live URL has been verified. Only use a host that explicitly supports Python 3.14.6 and the locked dependencies; hosting compatibility has not been verified.

- [ ] Deploy only after separate approval and after the approved repository exists.
- [ ] Check dashboard sections, filters, charts, and downloads in the hosted environment.
- [ ] Confirm persistence behavior before relying on local SQLite or generated files.
- [ ] Share a live URL only after opening and testing it.

This is a local, single-user synthetic-data demonstration, not a production-ready service. Do not use real business data without a separate security, privacy, persistence, and access-control review.
