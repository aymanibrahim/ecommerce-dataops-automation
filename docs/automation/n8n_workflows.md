# n8n workflow templates

Two importable JSON-shaped templates are stored in `integrations/n8n/`. Their JSON syntax can be checked locally, but they have not been imported or run in n8n. Review and customize them before activation.

## Daily Business Intelligence

File: `integrations/n8n/daily_business_intelligence.json`

The template starts on weekdays at 08:00 according to the workflow timezone. An Execute Command node calls:

```bash
uv run --python 3.14.6 python /ABSOLUTE/PATH/TO/REPOSITORY/scripts/run_automation.py --workflow daily_business_intelligence --output-dir /ABSOLUTE/PATH/TO/REPOSITORY/outputs --database /ABSOLUTE/PATH/TO/REPOSITORY/data/ecommerce_dataops_automation.sqlite3
```

Replace each path, confirm that `uv` is available to the n8n process, synchronize the project environment, and verify snapshot availability. This workflow is for self-hosted n8n with command execution enabled. It is not suitable for n8n Cloud as-is.

## Data Quality Investigation

File: `integrations/n8n/data_quality_investigation.json`

The template receives a webhook event and uses a Code node to check the event version, `event_id`, event type, and safe `run_id` syntax. It ignores event types other than `data_quality.completed`. Accepted events start the same deterministic Python quality workflow used locally:

```bash
uv run --python 3.14.6 python /ABSOLUTE/PATH/TO/REPOSITORY/scripts/run_automation.py --workflow data_quality_investigation --run-id <validated_run_id> --output-dir /ABSOLUTE/PATH/TO/REPOSITORY/outputs --database /ABSOLUTE/PATH/TO/REPOSITORY/data/ecommerce_dataops_automation.sqlite3
```

The Webhook node must be configured for Header Auth before activation. Replace the repository paths and set the local sender's matching auth header/value. The Code node validates the ID before passing it into the command.

## Delivery and idempotency

The project sender reuses an event ID during retry and sends it as an idempotency header. n8n should add durable event-ID deduplication before any non-idempotent side effect. The workflows only write deterministic run-scoped output files and do not send emails, make public posts, or modify source data. Repeated runs may rewrite the same files.

## Before activation

- Import both templates into a test n8n instance and confirm node versions and connections.
- Replace every path placeholder and verify the uv executable is available.
- Set the correct workflow timezone.
- Configure Header Auth and HTTPS on the quality webhook.
- Verify the self-hosted n8n process has least-privilege access to the project directory.
- Test with synthetic data and inspect outputs and execution logs.
- Keep notifications and other external actions disabled until separately approved.
