from __future__ import annotations

import sys
from collections.abc import Callable

from pyspark.sql import SparkSession

from hr_common.config import SilverRunConfig, is_glue_runtime
from hr_common.glue_runtime import (
    commit_glue_job,
    create_spark_session,
    init_glue_job,
    load_config_from_runtime,
)
from phase2.pipeline.conform_dimensions import run_conform_dimensions
from phase2.pipeline.entity_resolution import run_entity_resolution
from phase2.pipeline.payroll_summary import run_payroll_summary
from phase2.pipeline.timecard_summary import run_timecard_summary

STEP_HANDLERS: dict[str, Callable[[SparkSession, SilverRunConfig], object]] = {
    "entity_resolution": run_entity_resolution,
    "dimensions": run_conform_dimensions,
    "payroll_summary": run_payroll_summary,
    "timecard_summary": run_timecard_summary,
}


def run_glue_step(step: str, config_path: str | None = None) -> int:
    if step not in STEP_HANDLERS:
        raise ValueError(f"Unknown step: {step}")

    job = None
    if is_glue_runtime():
        from awsglue.utils import getResolvedOptions

        job_name = getResolvedOptions(sys.argv, ["JOB_NAME"])["JOB_NAME"]
        _, job = init_glue_job(job_name)

    cfg = load_config_from_runtime(config_path)
    spark = create_spark_session(f"hr-silver-{step}", local=not is_glue_runtime())
    succeeded = False
    try:
        STEP_HANDLERS[step](spark, cfg)
        succeeded = True
    finally:
        if not is_glue_runtime():
            spark.stop()
        if succeeded:
            commit_glue_job(job)
    return 0


def invoke_glue_step(step: str) -> None:
    """Top-level entry for ``silver_*.py`` scripts.

    Glue treats ``sys.exit()`` (even with code 0) as a job failure, so on Glue we
    return normally after ``job.commit()``. Local CLI keeps ``sys.exit`` for exit codes.
    """
    config_path = None if is_glue_runtime() else (sys.argv[1] if len(sys.argv) > 1 else None)
    exit_code = run_glue_step(step, config_path)
    if not is_glue_runtime():
        sys.exit(exit_code)
