# Automation security notes

## Data classification and current inputs

The repository and tests use synthetic datasets only. The automation event mapper forwards allow-listed aggregate counts, numeric metrics, workflow names, and safe relative report paths. It does not forward raw rows, rejected-record contents, customer identifiers, source row numbers, or free-text issue values.

Aggregates may still be sensitive when calculated from real business data. This release is not approved for real SME data. Keep all fixtures and published artifacts synthetic.

## Secrets and configuration

- `.env`, `.env.*`, Streamlit secrets, local databases, raw inputs, archives, generated logs, and most generated output are ignored by Git. `.env.example` contains placeholders only.
- The application reads environment variables; it does not automatically load a `.env` file.
- Never put a webhook URL or token in source code, committed workflow JSON, test output, or screenshots.
- Webhook credentials are passed in a configured header. URLs with embedded username/password are rejected.
- The sender requires HTTPS outside local loopback tests and keeps exception/response details out of logs.

## Webhook threat model

A webhook sends aggregate data outside the local process. The user selects the destination and must verify its ownership, authentication, data handling, retention, and access controls. The implementation does not maintain an approved-host allowlist. A malicious or mistaken HTTPS endpoint can receive the configured aggregate payload, so enable delivery only for a trusted destination.

The receiver must authenticate the request, validate event version and type, deduplicate `event_id`, restrict actions, and avoid treating report path strings as public URLs. No inbound webhook endpoint exists in the project. Do not expose n8n publicly without authentication and TLS.

The SQLite outbox persists before sending and supports at-least-once replay. A timeout may occur after the receiver accepted an event. Use durable receiver-side idempotency before adding notifications or other side effects.

## Workflow execution

Local report workflows read pipeline CSV snapshots and write JSON/Markdown. They do not execute commands based on report content or alter source rows. The pull-request reviewer reads a bounded UTF-8 diff as text, searches a small set of patterns, and omits added source text from its findings. It does not execute the diff or post to GitHub.

The n8n templates include an Execute Command step for a self-hosted n8n process that can access the project files. Keep the templates inactive until paths, webhook authentication, filesystem permissions, allowed commands, and event validation have been reviewed. Do not use those templates on a public n8n instance without adapting the threat model.

## Optional LLM adapter

The external LLM adapter does not read environment variables or make network requests by itself. A caller must supply an HTTPS endpoint, key, and transport explicitly. It accepts numeric aggregate structures and rejects free text and keys associated with personal or secret fields. The current workflows do not call the adapter. External model providers may retain prompts; no provider is configured or approved in this project.

## CI boundary

GitHub Actions uses synthetic fixtures and local tests. `WEBHOOK_ENABLED=false` is configured in the workflow. No production pipeline schedule, webhook credential, Manus integration, n8n connection, external LLM call, comment, merge, or notification is part of CI.

## Remaining security work

Before any real-data or production use, define authentication and authorization, tenant isolation, data-retention/deletion, secret rotation, destination allowlisting, event-signature requirements, log retention, dependency update policy, backup/restore, incident response, and a formal privacy/security review. These controls are outside the current portfolio scope.
