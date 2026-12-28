# Webhook delivery boundary

This project sends outbound HTTPS JSON events to a user-configured Manus Automations Webhook Trigger or n8n Webhook node. It does not host an inbound webhook endpoint, REST API, health route, or output-fetch service. No FastAPI dependency is used.

## Configuration

The default is local-only. To select an external receiver, provide these environment variables in the process that runs the CLI:

```dotenv
AUTOMATION_PROVIDER=n8n
WEBHOOK_ENABLED=true
AUTOMATION_WEBHOOK_URL=https://example.invalid/replace-with-generated-url
AUTOMATION_AUTH_HEADER=Authorization
AUTOMATION_AUTH_VALUE=replace-with-secret
AUTOMATION_TIMEOUT_SECONDS=10
AUTOMATION_MAX_RETRIES=3
```

For Manus, set `AUTOMATION_PROVIDER=manus`. Obtain the URL and header name/value from the destination service itself. The placeholder URL above is not a working endpoint. Never commit a configured `.env` file.

The sender requires HTTPS except for explicitly enabled loopback use in tests. It bounds timeout to at most 30 seconds and retries to at most five. It retries network errors, HTTP 429, and HTTP 5xx. It does not retry other 4xx responses inside one send attempt. Authentication failures should be corrected before manual replay.

## Request format

The body is the versioned JSON event defined in [events.md](events.md). Requests use `Content-Type: application/json` and `Idempotency-Key: <event_id>`. The event contains aggregate row counts, numeric KPI reconciliation values, workflow identifiers, and safe relative output paths. It does not include report bodies or row-level source records.

The configured authentication header is sent on every request. URL credentials are rejected. Response bodies and secret values are not logged or returned in CLI errors. Receiver-side deduplication by `event_id` is required because network delivery is at-least-once.

## Outbox and replay

Events are persisted in `event_outbox` before the HTTP attempt. Failed or disabled delivery remains visible for inspection and manual replay:

```bash
uv run --python 3.14.6 python scripts/run_automation.py --replay-pending
```

After changing provider configuration, replay only after confirming the destination and authentication. The command reuses the original event IDs.

## No inbound API

Manus/n8n can receive the event summary, but the project provides no route for them to retrieve CSV output contents or start a pipeline remotely. The `report_paths` values are relative names for local operators, not public URLs. An external workflow needing output contents requires a separately designed and secured data-access mechanism. This release intentionally avoids an always-on API service.
