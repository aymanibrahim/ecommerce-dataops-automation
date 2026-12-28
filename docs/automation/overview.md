# Automation layer: implementation status

The local automation layer is implemented and runs without Manus, n8n, an LLM, or a paid service. It provides validated versioned events, a SQLite outbox/execution log, deterministic report workflows, optional outgoing HTTPS webhook adapters, and a one-shot CLI. External Manus/n8n configuration and remote CI execution remain unverified.

The installable package lives in `src/ecommerce_dataops/`; reusable automation is under `src/ecommerce_dataops/automation/`, with the optional AI boundary under `src/ecommerce_dataops/automation/ai/`. n8n JSON templates live in `integrations/n8n/`.

## Status by component

| Component | Status | Evidence or boundary |
|---|---|---|
| Core ETL and dashboard | Implemented | Python/Pandas pipeline, SQLite data model, five-section Streamlit app, native/ECharts chart rendering. |
| Pipeline lifecycle events | Implemented for CLI | `uv run --python 3.14.6 python scripts/run_pipeline.py` writes aggregate-only events; calling `run_pipeline()` directly has no automation side effect. |
| Event schema and payload mapper | Implemented | Version `1.0`, UTC timestamps, allow-listed event types/data keys, safe relative paths, no raw rows. |
| Outbox and execution log | Implemented | Separate SQLite file; unique `event_id`; outbox persistence before delivery; replay command available. |
| Local workflows | Implemented | Daily BI, quality investigation, marketing performance, weekly executive report, and static diff review write JSON and Markdown. |
| Deterministic insights | Implemented | Calculated facts stay separate from hypotheses. Current workflows do not make LLM calls or generate causal explanations. |
| External LLM adapter | Boundary only | Requires explicit HTTPS endpoint, key, and injected transport; not wired to workflow execution and makes no implicit network call. |
| Manus adapter | Implemented, unconfigured | Posts to a user-created Manus Automations Webhook Trigger. No Manus API task creation or configuration is performed. |
| n8n adapter/templates | Implemented/prepared, untested | Posts to a user-created n8n Webhook. JSON templates are inactive and must be imported/configured/tested by the user. |
| Recurring scheduling | External | One-shot Python adapter is provided. Use cron/Task Scheduler or a separately configured Manus/n8n schedule. No long-running scheduler is included. |
| Inbound API | Not implemented | No FastAPI server is needed for the current scope. |
| GitHub Actions | Authored, remotely unverified | Test workflow is local project content; no connected repository or successful remote run exists. |

## Data flow

ETL is the source of truth for cleaning, accepted/rejected dispositions, KPIs, and output publication. Its optional CLI adapter emits event summaries after the snapshot is published. Local workflow scripts read the same snapshot and write derived JSON/Markdown files. A configured webhook may send an event envelope to an external automation service.

The event payload contains counts, numeric metrics, and relative paths. It does not contain output bodies or row-level records. No inbound endpoint or filesystem share is provided.

## Event names

The contract defines `pipeline.started`, `pipeline.completed`, `pipeline.failed`, `data_quality.completed`, `data_quality.critical_issue`, `kpi.report_generated`, `automation.completed`, and `automation.failed`. Successful pipeline runs emit lifecycle, quality, and KPI events; caught failures emit `pipeline.failed`. Workflow runs emit KPI events when applicable and automation completion/failure events. `data_quality.critical_issue` is reserved but not emitted because no business-approved threshold exists.

## Run locally

```bash
uv run --python 3.14.6 python scripts/run_pipeline.py
uv run --python 3.14.6 python scripts/run_automation.py --workflow daily_business_intelligence
uv run --python 3.14.6 python scripts/run_automation.py --workflow data_quality_investigation
uv run --python 3.14.6 python scripts/run_automation.py --workflow marketing_performance
uv run --python 3.14.6 python scripts/run_automation.py --workflow weekly_executive_insights
uv run --python 3.14.6 python scripts/run_automation.py --replay-pending
```

The pull-request workflow requires `--diff-path` and performs static checks only. See [local automation](local_automation.md), [events](events.md), and [security](security.md).

## Provider setup

- [Manus setup](manus_setup.md) describes the user-created Webhook Trigger and prompt templates.
- [n8n setup](n8n_setup.md) describes self-hosted workflow templates and credential configuration.
- [Webhook boundary](webhook_api.md) documents outbound requests and replay behavior.

Example integrations have not been executed in Manus or n8n. Keep delivery disabled until a user creates and tests the destination workflow.
