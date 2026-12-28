# Example Manus automation prompts

These are prompt templates for a user-created Manus Automation. They are not executed or validated by this repository. The webhook payload contains aggregate event data and relative report paths, not report contents. Attach or provide only an approved sanitized report if more context is needed.

## Pipeline and data-quality event review

```text
You receive a versioned synthetic-data portfolio event. First validate event_version is "1.0" and event_type is one of the documented event types. Use only aggregate_counts, metrics, quality_summary, workflow, and report_paths from the payload.

Summarize observed counts and validation status as measured facts. Keep any possible cause in a separate section labeled Hypotheses; do not present a hypothesis as a finding. If a report body is not attached, say that it was not provided. Do not infer customer behavior, access local paths, request raw records, modify source data, send notifications, or trigger another system. Recommend an operator review only.
```

## Executive report from an approved sanitized artifact

```text
Use only the attached sanitized JSON/Markdown report and the event envelope. List calculated values with units and their stated date/run scope. State missing comparators, empty periods, zero denominators, current-cost gross-profit limits, and marketing-attribution limits when they appear in the report. Separate recommendations from measured facts. Do not fabricate trends, client outcomes, or causal explanations. Do not publish, email, merge, or change source data. Ask for human approval before any external action.
```

## Pull-request review summary

```text
Review only the user-supplied diff and approved project documentation. Identify concrete risks and missing tests, quote only short code excerpts necessary to explain a finding, and do not claim tests were run unless an execution result is supplied. Never reveal secrets from the diff in the report. Do not post a comment, approve, or merge the pull request. Return findings for human review.
```

## Operating boundary

The deterministic Python workflows remain the source of calculated KPI facts. Manus may interpret an explicitly supplied, sanitized report, but its output is not used by the ETL and does not write into SQLite or change source records.
