# E-Commerce DataOps & AI Automation Platform — Limitations and Future Work

## Current scope

This is a single-user portfolio implementation built with synthetic data. It has a batch ETL pipeline, read-only dashboard, deterministic report workflows, a versioned event envelope, SQLite execution/outbox logging, and optional outgoing webhook adapters. A public Streamlit Community Cloud demo is deployed, but the project has not been validated with real SME exports, production volumes, concurrent users, production security requirements, or durable hosted storage.

The public repository is [ecommerce-dataops-automation](https://github.com/aymanibrahim/ecommerce-dataops-automation) and the demo is [ecommerce-dataops-automation.streamlit.app](https://ecommerce-dataops-automation.streamlit.app/). GitHub Actions has run on GitHub; commit `63afe33` failed because tracked generated outputs drifted from the seeded dashboard assertion, and the follow-up restores the reproducible exports. Manus and n8n adapters and destination actions still require account-specific configuration or execution. Captured synthetic Manus screenshots document the UI evidence but do not prove a reusable integration for every account. No claim of production readiness is made.

## Data ingestion and storage boundaries

- **Fixed local inputs:** ETL reads four fixed filenames from one directory. There is no browser upload, connector, incremental ingestion, or source schedule. An operator or external scheduler starts the CLI.
- **Full snapshots only:** the input files are expected to describe one complete, same-run snapshot. CDC, partial refreshes, source-delete detection, and cross-period deduplication are not implemented.
- **No persisted typed staging:** raw frames are held in memory, archived as original files, and recorded as parsed JSON in SQLite. There is no typed staging table or dedicated persisted quality-issue ledger.
- **No analytical SQL layer:** Python calculates KPIs and rollups. SQLite stores cleaned rows and analytics payloads but has no SQL fact views.
- **No run-history UI:** the dashboard uses latest-run metadata when available. Users cannot select older runs from the dashboard.
- **Local filesystem and SQLite:** multi-user access, concurrency guarantees, durable hosted volumes, backup/restore, retention, and disaster recovery are not implemented or tested.
- **No application authentication:** the dashboard has no login, role model, tenant separation, or private-data access controls.

## Automation and AI boundaries

- **Local workflows are deterministic templates:** daily BI compares the latest available date with the immediately preceding calendar date only when that date is present. Weekly reporting covers the seven calendar days ending at the latest sales date. It does not impute missing dates or calculate verified causal explanations.
- **Quality thresholds remain undefined:** error and warning findings are grouped and mapped to review levels. No business-approved criticality threshold exists, so `data_quality.critical_issue` is defined but not emitted and row-level rejections do not automatically block published outputs.
- **Pull-request review is narrow:** it examines a supplied unified diff for a few deterministic patterns. It does not access GitHub metadata, run a full code-quality audit, post comments, approve, or merge.
- **External webhooks are optional and unverified:** Manus/n8n URLs, credentials, destination workflows, and recipient actions require user configuration. The sender persists events before delivery and may replay them. Delivery is at-least-once, so receivers must deduplicate `event_id`.
- **No inbound API:** there is no FastAPI server, inbound webhook receiver, or remote report-fetch endpoint. n8n workflows that call local scripts require a self-hosted runner with access to the project directory.
- **LLM adapter is not wired to reports:** workflows use deterministic calculations. The LLM interface requires explicit construction and an injected transport; there is no built-in API client or implicit network/credential lookup. No model response is used for financial calculations.
- **No long-running scheduler:** `OneShotScheduler` wraps the same workflow entrypoint; recurrence is owned by cron, Windows Task Scheduler, Manus Automations, or n8n. Those external schedulers are not configured here.

## Business and data risks

### Currency policy

The pipeline infers the run currency from the most frequent syntactically valid sales/marketing currency code, using an alphabetical tie-break. It rejects otherwise valid rows in other currencies. It does not validate codes against a currency registry or convert amounts. Confirm the reporting-currency policy before use beyond synthetic data.

### Revenue and order status

Net merchandise sales are gross line sales less discounts. Tax and shipping are separate. The model treats `completed`, `cancelled`, and `refunded` as whole-order statuses. Partial refunds, returns, settlement, and accounting recognition are not modeled.

### Product cost and estimated gross profit

Estimated COGS uses the same-run current product `unit_cost` for each completed line. It is not historical cost-at-sale or a supplier ledger. Estimated gross profit excludes operating expenses and is not an accounting measure.

### Marketing attribution

Only explicit claims for complete, unique, same-day completed orders with matching net value and currency receive credit. Missing evidence, duplicated IDs, partial matches and delayed conversions cannot verify revenue. Matching confirms an amount, not the cause of a sale. [Field mapping](source_mapping.md) is an example, not a connector. [Measured performance](performance.md) applies to local synthetic runs only.

### Quality score

The dashboard quality score is accepted source rows divided by total source rows. Warning-only rows count as accepted. It is not a field-completeness or business-risk score. Distinct affected-row cards may overlap.

### Data privacy

Fixtures use synthetic IDs and contain no real customer records. IDs in a real system can still be linkable. Keep repository data, examples, tests, and screenshots synthetic. A real-data workflow requires separate approval and documented ownership, lawful basis, access, retention, and deletion controls.

## Deployment and verification

The synthetic demo is deployed at [ecommerce-dataops-automation.streamlit.app](https://ecommerce-dataops-automation.streamlit.app/). SQLite databases are ignored and are not included in the hosted deployment. When the file is absent, the dashboard shows an informational note and reads the committed CSV reports; that fallback is functional but is not durable business storage. The app's interactive hosted behavior and exact Cloud Python patch should be checked in Community Cloud before relying on deployment-specific details.

The local Pytest suite and compile/dependency checks are the supported verification path, and the same checks are also defined in GitHub Actions. Manus/n8n test imports, webhook authentication, recipient behavior, and schedule timezones remain to be verified by the user in those services.

## Prioritized next work

1. Confirm currency, revenue/status semantics, and snapshot completeness with a business owner before mapping real data.
2. Add a source-mapping/upload workflow with file size/path controls if browser ingestion is needed.
3. Add typed staging or a persisted issue ledger only if audit needs justify schema growth.
4. Define business-approved critical issue thresholds and event routing before emitting critical alerts or blocking downstream reports.
5. Import and test the n8n workflows; configure and test a Manus Webhook Trigger only after the user selects an account and destination.
6. Keep the seeded compatibility exports synchronized with the fixtures and verify a clean GitHub Actions run after source or generated-output changes.
7. Re-test representative SME export sizes, dashboard response time, backup/restore, and access controls before considering business deployment.
8. Add currency configuration/conversion only with an approved source, timestamp policy, rounding rule, and audit trail.

These items are future work, not delivered capabilities.
