#!/usr/bin/env python
"""Run deterministic reports and optional webhook delivery against a published snapshot."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ecommerce_dataops.automation.config import dispatcher_from_environment
from ecommerce_dataops.automation.events import create_event
from ecommerce_dataops.automation.execution_log import ExecutionLog
from ecommerce_dataops.automation.workflows import WORKFLOW_NAMES, WorkflowError, run_workflow


def _dispatch(dispatcher, event) -> dict[str, object]:
    result = dispatcher.dispatch(event)
    return {
        "delivered": result.delivered,
        "attempts": result.attempts,
        "status_code": result.status_code,
        "error_code": result.error_code,
        "duplicate": result.duplicate,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", choices=WORKFLOW_NAMES)
    parser.add_argument("--replay-pending", action="store_true", help="Retry pending/retry outbox events using the current provider configuration")
    parser.add_argument("--output-dir", default="outputs", help="Pipeline output directory (default: outputs)")
    parser.add_argument("--database", default="data/ecommerce_dataops_automation.sqlite3", help="Pipeline SQLite database")
    parser.add_argument("--run-id", help="Use this published snapshot; default selects the latest published run")
    parser.add_argument("--automation-output-dir", default="outputs/automation")
    parser.add_argument("--diff-path", help="Required for pull_request_review; path to a user-provided unified diff")
    args = parser.parse_args(argv)
    if args.replay_pending == bool(args.workflow):
        parser.error("provide exactly one of --workflow or --replay-pending")

    automation_dir = Path(args.automation_output_dir).expanduser().resolve()
    log = ExecutionLog(automation_dir / "automation.sqlite3")
    dispatcher = dispatcher_from_environment(log)
    execution_id = str(uuid.uuid4())
    workflow_name = args.workflow or "replay_pending_events"
    log.start(execution_id, workflow_name, args.run_id)

    if args.replay_pending:
        try:
            deliveries = dispatcher.replay_pending()
            log.finish(execution_id, "completed")
            result = [
                {"event_id": item.event_id, "delivered": item.delivered, "attempts": item.attempts,
                 "status_code": item.status_code, "error_code": item.error_code}
                for item in deliveries
            ]
            print(json.dumps({"replayed": len(result), "deliveries": result}, indent=2, sort_keys=True))
            return 0 if all(item["delivered"] for item in result) else 1
        except Exception as exc:
            log.finish(execution_id, "failed", "OUTBOX_REPLAY_ERROR")
            print(f"outbox replay error: {type(exc).__name__}", file=sys.stderr)
            return 2

    try:
        result = run_workflow(
            args.workflow,
            output_dir=args.output_dir,
            database_path=args.database,
            run_id=args.run_id,
            automation_output_dir=automation_dir,
            diff_path=args.diff_path,
        )
        report_paths = {key: Path(path).name for key, path in result["paths"].items()}
        event_deliveries: dict[str, object] = {}
        if args.workflow != "pull_request_review":
            kpi_event = create_event(
                "kpi.report_generated",
                execution_id=execution_id,
                run_id=result["run_id"],
                status="completed",
                data={"workflow": args.workflow, "report_paths": report_paths},
            )
            event_deliveries["kpi.report_generated"] = _dispatch(dispatcher, kpi_event)
        completed_event = create_event(
            "automation.completed",
            execution_id=execution_id,
            run_id=result["run_id"],
            status="completed",
            data={"workflow": args.workflow, "report_paths": report_paths},
        )
        event_deliveries["automation.completed"] = _dispatch(dispatcher, completed_event)
        log.finish(execution_id, "completed")
        result["event_deliveries"] = event_deliveries
        print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        try:
            failure_event = create_event(
                "automation.failed",
                execution_id=execution_id,
                run_id=None,
                status="failed",
                data={"workflow": args.workflow, "aggregate_counts": {"failure_present": 1}},
            )
            _dispatch(dispatcher, failure_event)
        except Exception:
            # Preserve the original workflow failure and never log provider detail.
            pass
        log.finish(execution_id, "failed", "AUTOMATION_ERROR")
        message = str(exc) if isinstance(exc, (WorkflowError, ValueError)) else type(exc).__name__
        print(f"automation error: {message}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
