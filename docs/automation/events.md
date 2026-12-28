# Automation event contract

## Envelope version 1.0

Every event is a JSON object with these required fields:

| Field | Type | Rule |
|---|---|---|
| `event_id` | string | Unique ID for one event. Reuse it on retries and receiver deduplication. |
| `event_type` | string | One of the supported names below. |
| `event_version` | string | Must be `1.0` for this schema. |
| `timestamp` | string | UTC ISO-8601 timestamp ending in `Z`. |
| `project` | string | Canonical slug `ecommerce-dataops-automation`. |
| `execution_id` | string | Unique for a pipeline/workflow invocation. |
| `run_id` | string or null | Deterministic pipeline snapshot ID, when available. |
| `status` | string | Safe status slug such as `running`, `published`, `published_with_rejections`, `completed`, or `failed`. |
| `data` | object | Only allow-listed aggregate fields and relative report paths. |

Example with synthetic values:

```json
{
  "event_id": "evt_example_01",
  "event_type": "pipeline.completed",
  "event_version": "1.0",
  "timestamp": "2026-12-27T08:00:00.000Z",
  "project": "ecommerce-dataops-automation",
  "execution_id": "exec_example_01",
  "run_id": "run_0123456789abcdefabcd",
  "status": "published_with_rejections",
  "data": {
    "aggregate_counts": {
      "source_rows": 2140,
      "accepted_rows": 2006,
      "rejected_rows": 134,
      "issue_count": 142,
      "warning_count": 8
    },
    "metrics": {"net_sales": 1250000},
    "report_paths": {"quality_report.csv": "runs/run_0123456789abcdefabcd/quality_report.csv"}
  }
}
```

The example numbers illustrate a JSON shape only; use the event values from an actual local run.

## Supported event types and current emitters

| Event type | Emitter | Status |
|---|---|---|
| `pipeline.started` | Pipeline CLI | Emitted before the ETL attempt when the event bridge initializes. |
| `pipeline.completed` | Pipeline CLI | Emitted after successful publication. |
| `pipeline.failed` | Pipeline CLI | Emitted for the pipeline exceptions handled by its CLI. |
| `data_quality.completed` | Pipeline CLI | Emitted after a successful quality/report publication with aggregate counts. |
| `data_quality.critical_issue` | Reserved contract | Not emitted; no approved critical threshold is configured. |
| `kpi.report_generated` | Pipeline CLI and report-workflow CLI | Emitted when pipeline reports or an applicable workflow report is created. |
| `automation.completed` | Workflow CLI | Emitted after a deterministic workflow report is generated. |
| `automation.failed` | Workflow CLI | Emitted for a failed workflow attempt where the local outbox remains available. |

The pipeline CLI's lifecycle bridge is best effort. If it cannot create the outbox, it records a safe warning and continues the ETL. `run_pipeline()` itself does not import the automation package.

## Data validation and privacy

The `Event` validator checks required envelope keys, event type, schema version, timestamp timezone, project slug, identifier syntax, status syntax, allowed `data` keys, numeric aggregate values, and safe relative paths. It rejects strings in aggregate metric objects and flags key names associated with customer data, secrets, or row-level identifiers. Report contents and exception messages are not copied into events.

Consumers should ignore or quarantine unsupported versions rather than guessing at a schema. Incompatible payload changes require a new version. Current version 1.0 uses only aggregate counts, numeric metrics, quality summaries, safe relative report paths, and a workflow slug.

## Delivery semantics

The sender persists each event before delivery. `event_id` is the SQLite outbox primary key and the HTTP `Idempotency-Key`. Re-delivery uses the same event ID. A process/network failure after a receiver accepts a request can still cause duplicate delivery, so each receiver must deduplicate event IDs. The sender does not claim exactly-once delivery.
