# n8n setup

The project includes an outgoing n8n webhook adapter and two workflow JSON templates in `integrations/n8n/`. Neither template has been imported or executed in an n8n instance. They are examples, not verified production workflows.

## Requirements and operating model

Use self-hosted n8n on a machine where the project directory, uv-managed Python 3.14.6 environment, synthetic inputs, outputs, and SQLite database are accessible. The example workflows use an Execute Command node. The core project itself does not require Docker or n8n.

The daily workflow starts the local report runner from an n8n schedule. The quality workflow receives the pipeline's `data_quality.completed` event, validates its envelope/run ID, then starts the local quality report runner. If n8n runs on another host, replace the paths and execution method with a separately designed, authenticated mechanism. This repository has no inbound report API.

## Import and configure

1. Start a self-hosted n8n instance using the official [installation guide](https://docs.n8n.io/hosting/).
2. Import `integrations/n8n/daily_business_intelligence.json` and `integrations/n8n/data_quality_investigation.json` using n8n's workflow import function.
3. In each Execute Command node, replace `/ABSOLUTE/PATH/TO/REPOSITORY` with the local checkout path. Confirm that `uv` is on the process `PATH`, the locked environment is synchronized, and the database path is correct.
4. In the quality workflow's Webhook node, configure Header Auth in n8n before activating or exposing the workflow. The checked-in template contains no credential or secret. Do not expose an unauthenticated webhook.
5. Save and activate the workflow only after validating the command, working directory, filesystem permissions, authentication, and timezone. The schedule node uses the workflow timezone; set it intentionally.
6. Copy the quality workflow's production webhook URL and configured auth header into the local environment:

```dotenv
AUTOMATION_PROVIDER=n8n
WEBHOOK_ENABLED=true
AUTOMATION_WEBHOOK_URL=https://your-n8n-host/webhook/ecommerce-dataops-quality
AUTOMATION_AUTH_HEADER=your-configured-header-name
AUTOMATION_AUTH_VALUE=your-private-secret
```

The sender requires HTTPS except for loopback unit tests. n8n has separate test and production webhook URLs. Activate the workflow to register its production URL; use the test URL only during a controlled test. See the official [Webhook node documentation](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/) and [Schedule Trigger documentation](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.scheduletrigger/).

## Test with synthetic data

1. Keep `WEBHOOK_ENABLED=false` until the receiver has authentication configured.
2. Confirm the pipeline works locally and produces a published snapshot.
3. Test the n8n Webhook node with a synthetic version `1.0` event; confirm invalid event versions and IDs are rejected by the Code node.
4. Configure the production URL and credentials, run a synthetic pipeline, then verify one expected output under `outputs/automation/<run_id>/`.
5. Review n8n execution logs and the local outbox. Do not include raw rows, credentials, or databases in an exported workflow.

No n8n test has been performed for this project. Keep external delivery or notification actions disabled until the exact workflow has been reviewed and successfully tested by its owner.
