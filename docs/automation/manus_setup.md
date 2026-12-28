# Manus Automations setup

The Manus adapter sends project events to a Webhook Trigger that the user creates in Manus Automations. It does not create an Automation, configure a trigger, call a Manus task API, or retrieve reports. The screenshots below document a captured synthetic event-summary workflow; they do not replace an account-specific webhook test.

## Create the receiving trigger

1. In Manus, open Automations and create an automation with a Webhook trigger. The official [Automations guide](https://manus.im/docs/automations) describes available triggers and setup.
2. Create the trigger and open its settings. Copy the generated webhook URL and the authentication header name/value shown for that trigger. Keep the URL and value private.
3. Add instructions to the automation that validate the event version and type, treat all payload values as untrusted, and use only the provided aggregate fields. Do not ask the automation to infer customer-level behavior from missing data.
4. Test the trigger with a synthetic event before configuring the local sender. Keep any external action behind a human approval step.

## Captured Manus interface

The following screenshots show the intended receiving workflow using synthetic E-Commerce DataOps event summaries. The first shows received updates, the second shows the event envelope and aggregate fields, and the third shows the active trigger and its safety instructions.

![Manus Updates showing E-Commerce DataOps event summaries](../../screenshots/m1_manus_updates.png)

![Manus update details showing pipeline, data-quality, KPI, and automation events](../../screenshots/m2_manus_update_details.png)

![Manus Manage view showing the active E-Commerce DataOps event trigger](../../screenshots/m3_manus_manage_triggers.png)

These images are documentation evidence only. The repository does not claim that every account has this trigger configured, and no webhook secret is stored in the repository.

Manus schedules and event triggers operate in Manus Automations. They do not execute this project's local Python CLI or read its SQLite database. To run local report generation on a schedule, use cron, Windows Task Scheduler, or self-hosted n8n on a machine that has the project installed.

## Configure the local sender

Copy `.env.example` to `.env` and set the following values. The application does not automatically load `.env`; export the values into the process environment.

```dotenv
AUTOMATION_PROVIDER=manus
WEBHOOK_ENABLED=true
AUTOMATION_WEBHOOK_URL=https://replace-with-the-trigger-url
AUTOMATION_AUTH_HEADER=replace-with-the-header-name
AUTOMATION_AUTH_VALUE=replace-with-the-secret-value
AUTOMATION_TIMEOUT_SECONDS=10
AUTOMATION_MAX_RETRIES=3
```

Run a synthetic pipeline or workflow using the uv-managed Python 3.14.6 environment:

```bash
uv run --python 3.14.6 python scripts/run_pipeline.py
uv run --python 3.14.6 python scripts/run_automation.py --workflow data_quality_investigation
```

Inspect the local outbox and the CLI delivery summary. If delivery is deferred or fails, check the provider settings and replay pending events after correction:

```bash
uv run --python 3.14.6 python scripts/run_automation.py --replay-pending
```

## Payload and access scope

The event contains an event ID, event type/version, timestamp, project slug, run/execution identifiers, status, aggregate counts, selected numeric metrics, and relative output names. It does not include raw records or output bodies. Manus cannot fetch those files through this project because no inbound API is implemented. If analysis requires additional content, provide a separately approved sanitized summary through the Manus interface.

## Manual review

Before enabling a destination, verify who can access the Automation, where its received event data is retained, whether its action requires approval, and how webhook credentials are rotated. Do not send personal or confidential data. See [events](events.md), [webhook delivery](webhook_api.md), and [security](security.md).
