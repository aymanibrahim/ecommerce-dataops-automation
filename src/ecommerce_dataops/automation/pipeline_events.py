"""Optional CLI lifecycle events; pipeline calculations remain provider-independent."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any, Mapping

from .config import dispatcher_from_environment
from .events import create_event
from .execution_log import ExecutionLog
from .payloads import pipeline_payload

LOG = logging.getLogger(__name__)


class PipelineEventBridge:
    """Best-effort lifecycle event journal around the existing pipeline CLI."""

    def __init__(self, automation_output_dir: str | Path):
        self.execution_id = str(uuid.uuid4())
        self.log: ExecutionLog | None = None
        self.dispatcher = None
        try:
            root = Path(automation_output_dir).expanduser().resolve()
            self.log = ExecutionLog(root / "automation.sqlite3")
            self.dispatcher = dispatcher_from_environment(self.log)
            self.log.start(self.execution_id, "pipeline")
        except Exception as exc:
            # Automation is optional: a local outbox problem must not block ETL.
            LOG.warning("Pipeline event journal unavailable: error_type=%s", type(exc).__name__)
            self.log = None
            self.dispatcher = None

    def _emit(self, event_type: str, *, run_id: str | None = None,
              status: str = "completed", data: Mapping[str, Any] | None = None) -> None:
        if self.dispatcher is None:
            return
        try:
            self.dispatcher.dispatch(
                create_event(
                    event_type,
                    execution_id=self.execution_id,
                    run_id=run_id,
                    status=status,
                    data=data or {},
                )
            )
        except Exception as exc:
            # Do not expose exception text; it can contain paths or webhook details.
            LOG.warning("Pipeline event dispatch unavailable: error_type=%s", type(exc).__name__)

    def started(self) -> None:
        self._emit("pipeline.started", status="running", data={"workflow": "pipeline"})

    def completed(self, result: Mapping[str, Any], *, report_root: str | Path) -> None:
        run_id = str(result["run_id"]) if result.get("run_id") is not None else None
        status = str(result.get("status", "published"))
        payload = pipeline_payload(result, report_root=report_root)
        self._emit("pipeline.completed", run_id=run_id, status=status, data=payload)
        self._emit("data_quality.completed", run_id=run_id, status=status, data=payload)
        self._emit("kpi.report_generated", run_id=run_id, status=status, data=payload)
        if self.log is not None:
            try:
                self.log.finish(self.execution_id, "completed")
            except Exception as exc:
                LOG.warning("Pipeline execution log update failed: error_type=%s", type(exc).__name__)

    def failed(self, *, error_code: str = "PIPELINE_ERROR") -> None:
        self._emit(
            "pipeline.failed",
            status="failed",
            data={"workflow": "pipeline", "aggregate_counts": {"error_code_present": 1}},
        )
        if self.log is not None:
            try:
                self.log.finish(self.execution_id, "failed", error_code)
            except Exception as exc:
                LOG.warning("Pipeline execution log update failed: error_type=%s", type(exc).__name__)
