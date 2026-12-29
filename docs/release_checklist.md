# E-Commerce DataOps Automation — Release Checklist

## Release scope

This checklist describes a project release of the public repository [aymanibrahim/ecommerce-dataops-automation](https://github.com/aymanibrahim/ecommerce-dataops-automation). The associated Streamlit demonstration is [ecommerce-dataops-automation.streamlit.app](https://ecommerce-dataops-automation.streamlit.app/).

The project uses synthetic data only. It is a local, single-user batch ETL and reporting demonstration. It is not a production-ready service and does not claim real client processing, measured business savings, durable hosted storage or production authentication.

## Current validation summary

The current documented validation evidence is:

| Check | Result |
|---|---|
| Python runtime | CPython 3.14.6 |
| Dependency manager | uv with locked dependencies |
| Full local Pytest suite | 94 passed in 13.85 seconds on the latest run; three consecutive runs passed |
| Compilation | `compileall` completed without errors |
| Dependency integrity | `uv pip check` passed; 39 compatible packages recorded |
| Synthetic source rows | 2,140 |
| Accepted / rejected rows | 2,006 accepted / 134 rejected |
| Quality findings | 142 findings |
| Dashboard marketing spend | USD 172,003.82 in the seeded snapshot |
| Marketing reconciliation | USD 21,385.96 matched to 230 unique completed orders |
| Streamlit demo | Available at the public URL |

The validation figures describe the seeded synthetic fixture. They are not client outcomes.

## Pre-release checks

- [ ] Confirm the working tree contains only intended changes: `git status --short`.
- [ ] Review the staged diff: `git diff --cached --check` and `git diff --cached --stat`.
- [ ] Confirm no `.env`, API keys, credentials, local databases, virtual environments, caches, ZIP bundles or private data are staged.
- [ ] Confirm all datasets and identifiers are synthetic.
- [ ] Run the locked Python 3.14.6 checks from the repository root:

```bash
uv sync --python 3.14.6 --locked --group dev
uv run --python 3.14.6 python -m pytest -q
uv run --python 3.14.6 python -m compileall -q .
uv pip check --python .venv/bin/python
```

For Windows PowerShell, use `uv pip check --python .venv\Scripts\python.exe`.

- [ ] Confirm the dashboard fallback behavior remains neutral when SQLite is absent.
- [ ] Confirm generated outputs are reproducible from the documented synthetic generator and pipeline commands.
- [ ] Confirm the ETL-backed Streamlit AppTest uses a 60-second timeout to allow for slower CI runners; this is a test budget only and does not change application behavior.
- [ ] Confirm README, setup guide, KPI definitions, data-quality rules, project limitations and automation documentation match the implementation.
- [ ] Confirm the live Streamlit URL is available before linking it in release communications.
- [ ] Review the editable PPTX, PDF, LinkedIn post, technical deep dive and presentation script if they are part of the project package.

## Release commit and tag

Use a release commit that contains only the reviewed project changes. Replace the example commit message if the release has a more specific purpose.

```bash
git status --short
git add README.md docs/ tests/ src/ app.py pyproject.toml uv.lock requirements.txt .github/ screenshots/
git diff --cached --check
git commit -m "Prepare v0.2.0 project release"
```

Create an annotated tag after the release commit has passed the local checks:

```bash
git tag -a v0.2.0 -m "E-Commerce DataOps Automation v0.2.0"
git show --stat --oneline v0.2.0
```

Push the commit and tag to the existing remote:

```bash
git push origin main
git push origin v0.2.0
```

If the repository uses a different release branch, replace `main` with that branch. Do not force-push a release tag. If `v0.2.0` already exists remotely, stop and inspect the existing release instead of moving the tag.

## GitHub Release creation

### Browser procedure

1. Open the repository on GitHub.
2. Select **Releases** and choose **Draft a new release**.
3. Select the existing tag `v0.2.0`. If the tag is not listed, confirm that `git push origin v0.2.0` completed successfully.
4. Set the release title to `E-Commerce DataOps Automation v0.2.0`.
5. Use the validation summary below as the release description.
6. Attach the project PDF if the repository release is intended to distribute it. Attach the editable PPTX only if the repository's distribution policy permits binary project assets.
7. Keep **Set as a pre-release** selected if the release is being used for review only. Clear it for the intended public project release.
8. Review the tag, commit, description and attachments.
9. Select **Publish release**.
10. Open the published release URL and confirm that the tag points to the intended commit.

### Optional GitHub CLI procedure

If `gh` is installed and authenticated for this repository:

```bash
gh auth status
gh release create v0.2.0 \
  --title "E-Commerce DataOps Automation v0.2.0" \
  --notes-file /tmp/ecommerce-dataops-v0.2.0-notes.md
```

Create `/tmp/ecommerce-dataops-v0.2.0-notes.md` from the template below before running the command. Add `--draft` for a draft release or `--prerelease` for a review release. Review the repository and tag names before executing any command that publishes externally.

## GitHub Release description template

```markdown
## E-Commerce DataOps Automation v0.2.0

project release of a synthetic-data E-Commerce DataOps pipeline and Streamlit dashboard.

### Included capabilities

- Multi-source CSV ingestion for sales, customers, products and marketing.
- Raw-byte preservation and SHA-256 tracking.
- Explicit schema and data-quality validation.
- Accepted/rejected record separation with source-row lineage.
- Referential integrity and currency-policy checks.
- SQLite persistence and CSV report snapshots.
- Reconciled sales KPIs and marketing revenue verification.
- Deterministic reporting workflows and optional webhook boundaries.
- Streamlit dashboard with data-quality and export sections.
- Pytest suite and GitHub Actions CI.

### Validation summary

- Python: CPython 3.14.6.
- Tests: 94 passed locally in 13.85 seconds on the latest run; three consecutive runs passed.
- Compilation: passed.
- Dependency check: passed; 39 compatible packages recorded.
- Synthetic fixture: 2,140 source rows; 2,006 accepted; 134 rejected; 142 findings.
- Marketing reconciliation: USD 21,385.96 matched to 230 unique completed orders.

### Scope

This is a synthetic-data project demonstration. It does not claim real client processing, measured business savings or production readiness. Browser uploads, run-history selection, production authentication, live third-party connectors and durable multi-user hosted storage remain outside the implemented scope.

Live demo: https://ecommerce-dataops-automation.streamlit.app/
```

## Post-release checks

- [ ] Confirm the GitHub Release is published from the intended `v0.2.0` tag.
- [ ] Confirm GitHub Actions is green for the tagged commit.
- [ ] Confirm the live Streamlit app remains available.
- [ ] Confirm the release description contains the synthetic-data and limitation disclosures.
- [ ] Confirm attached PDF/PPTX files open successfully if included.
- [ ] Record the release URL and final commit SHA in the project notes.
- [ ] Do not publish real customer data, private databases, secrets or credentials.

## Known boundaries

The hosted Streamlit app is read-only and may use committed synthetic CSV reports when SQLite is unavailable. Community Cloud storage is not durable business storage. Optional Manus and n8n integrations require user-configured authentication and are not required for the core pipeline.