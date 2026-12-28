"""One-shot scheduler adapter; recurrent scheduling remains external."""

from __future__ import annotations

from .workflows import WORKFLOW_NAMES, run_workflow


class OneShotScheduler:
    def __init__(self, **workflow_options):
        self.workflow_options = workflow_options

    def run(self, workflow_name: str, *, run_id: str | None = None):
        if workflow_name not in WORKFLOW_NAMES:
            raise ValueError(f"Unknown workflow {workflow_name!r}.")
        return run_workflow(workflow_name, run_id=run_id, **self.workflow_options)
