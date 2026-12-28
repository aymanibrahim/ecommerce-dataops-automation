# Local automation

Local mode runs without Manus, n8n, an LLM, Docker, or paid services. The workflows read published CSV snapshots and write JSON/Markdown outputs. They do not alter source data or business tables.

## Prerequisites

From the project root, install the locked Python 3.14.6 environment with `uv sync --python 3.14.6 --locked --group dev`, generate synthetic fixtures, copy one complete four-file set to `data/raw/`, then run `uv run --python 3.14.6 python scripts/run_pipeline.py`. The workflow runner expects the latest published snapshot unless `--run-id` is supplied.

## Run a workflow

```bash
uv run --python 3.14.6 python scripts/run_automation.py --workflow daily_business_intelligence
uv run --python 3.14.6 python scripts/run_automation.py --workflow data_quality_investigation
uv run --python 3.14.6 python scripts/run_automation.py --workflow marketing_performance
uv run --python 3.14.6 python scripts/run_automation.py --workflow weekly_executive_insights
uv run --python 3.14.6 python scripts/run_automation.py --workflow pull_request_review --diff-path /path/to/change.diff
```

For a specific run:

```bash
uv run --python 3.14.6 python scripts/run_automation.py \
  --workflow weekly_executive_insights \
  --run-id run_0123456789abcdefabcd \
  --output-dir outputs \
  --database data/ecommerce_dataops_automation.sqlite3
```

Reports appear under `outputs/automation/<run_id>/` as paired `.json` and `.md` files. The pull-request workflow scans the supplied diff only; it does not query GitHub.

## Outbox and execution log

The CLI stores execution state and events in `outputs/automation/automation.sqlite3`. When `AUTOMATION_PROVIDER=local` (the default), events are persisted and acknowledged locally. If an external provider is selected but `WEBHOOK_ENABLED=false`, events remain pending without network traffic.

After configuring and verifying an HTTPS webhook destination, replay pending events with:

```bash
uv run --python 3.14.6 python scripts/run_automation.py --replay-pending
```

Replay is manual. Delivery is at-least-once, and the receiving system must deduplicate `event_id`. Do not include database files in Git.

## Pipeline lifecycle events

`uv run --python 3.14.6 python scripts/run_pipeline.py` emits lifecycle events by default through a best-effort adapter. Skip optional CLI event journaling with:

```bash
uv run --python 3.14.6 python scripts/run_pipeline.py --no-automation-events
```

The core `run_pipeline()` function has no automation side effect. If the outbox is unavailable, the CLI logs a safe warning and continues the pipeline.

## Local scheduling

Use the same one-shot uv commands from cron, Windows Task Scheduler, or another operator-controlled scheduler. Ensure the scheduler's `PATH` includes the uv executable. Example weekday cron entry:

```cron
0 8 * * 1-5 cd /absolute/path/to/project && uv run --python 3.14.6 python scripts/run_automation.py --workflow daily_business_intelligence >> /absolute/path/to/project/outputs/automation/daily.log 2>&1
```

Set the machine timezone intentionally. Ensure the working directory, uv installation, source snapshot, and database path are correct. This example is documentation only; no scheduler has been installed or tested. Do not run multiple pipeline jobs concurrently against the same files without evaluating SQLite locking and snapshot publication behavior.

## Optional webhook configuration

The code reads environment variables and does not automatically load `.env`. Copy `.env.example` to `.env`, fill in a user-created webhook URL and auth header only when needed, and export those values in the shell or scheduler process. Keep `WEBHOOK_ENABLED=false` for local-only use. See [webhook setup](webhook_api.md) and [security](security.md).
