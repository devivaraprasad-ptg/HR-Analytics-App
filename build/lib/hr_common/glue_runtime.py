from __future__ import annotations

import sys
from typing import Any

from pyspark.sql import SparkSession

from hr_common.config import (  # noqa: F401 — re-exported for Glue job scripts
    SilverRunConfig,
    is_glue_runtime,
    load_silver_config,
    silver_config_from_dict,
)


def create_spark_session(app_name: str, local: bool = True) -> SparkSession:
    if is_glue_runtime():
        from awsglue.context import GlueContext
        from pyspark.context import SparkContext

        glue_context = GlueContext(SparkContext.getOrCreate())
        spark = glue_context.spark_session
        spark.conf.set("spark.sql.sources.partitionOverwriteMode", "dynamic")
        spark.sparkContext.setLogLevel("WARN")
        return spark

    from hr_common.spark import create_spark_session as _local_spark

    return _local_spark(app_name, local=local)


def init_glue_job(job_name: str):
    from awsglue.context import GlueContext
    from awsglue.job import Job
    from pyspark.context import SparkContext

    glue_context = GlueContext(SparkContext.getOrCreate())
    job = Job(glue_context)
    job.init(job_name, _glue_resolved_args())
    return glue_context, job


def _glue_resolved_args() -> dict[str, str]:
    from awsglue.utils import getResolvedOptions

    return getResolvedOptions(
        sys.argv,
        [
            "JOB_NAME",
            "scale",
            "data_lake_bucket",
            "bronze_prefix",
            "silver_prefix",
            "pipeline_version",
            "aws_region",
        ],
    )


def load_config_from_runtime(config_path: str | None = None) -> SilverRunConfig:
    if is_glue_runtime():
        args = _glue_resolved_args()
        return silver_config_from_dict(
            {
                "scale": args["scale"],
                "data_lake_bucket": args["data_lake_bucket"],
                "bronze_prefix": args["bronze_prefix"],
                "silver_prefix": args["silver_prefix"],
                "pipeline_version": args["pipeline_version"],
                "aws_region": args["aws_region"],
                "use_s3": True,
            }
        )
    if config_path:
        return load_silver_config(config_path)
    raise ValueError("config_path is required outside of AWS Glue")


def commit_glue_job(job: Any) -> None:
    if job is not None:
        job.commit()
