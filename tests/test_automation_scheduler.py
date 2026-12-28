from __future__ import annotations

import pytest

from ecommerce_dataops.automation.scheduler import OneShotScheduler


def test_scheduler_only_accepts_named_one_shot_workflows():
    scheduler = OneShotScheduler(output_dir="/definitely/missing", database_path="/definitely/missing.db")
    with pytest.raises(ValueError, match="Unknown workflow"):
        scheduler.run("arbitrary_script")
