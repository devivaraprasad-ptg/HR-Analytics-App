from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from aws_cdk import aws_glue as glue

from glue_job_factory import GlueJobFactory, GlueJobSpec

SILVER_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "phase2" / "schemas" / "silver_tables.yaml"

# Glue/Athena column type overrides; anything not listed defaults to string.
_COLUMN_TYPES: dict[str, str] = {
    "gross_pay": "double",
    "net_pay": "double",
    "amount": "double",
    "total_hours": "double",
    "overtime_hours": "double",
    "kronos_match_confidence": "double",
    "adp_match_confidence": "double",
    "affected_fact_rows": "bigint",
    "exception_flag": "boolean",
}


def _load_silver_schema() -> dict[str, Any]:
    with open(SILVER_SCHEMA_PATH, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def _columns_for(table_columns: list[str], partition_keys: list[str]) -> list[glue.CfnTable.ColumnProperty]:
    return [
        glue.CfnTable.ColumnProperty(name=col, type=_COLUMN_TYPES.get(col, "string"))
        for col in table_columns
        if col not in partition_keys
    ]

SPARK_TIMECARD_CONF = (
    "spark.sql.adaptive.enabled=true "
    "--conf spark.sql.shuffle.partitions=200 "
    "--conf spark.sql.files.maxPartitionBytes=134217728"
)


def create_silver_glue_jobs(
    factory: GlueJobFactory,
    jobs_config: dict[str, Any],
    artifact_version: str,
    scripts_prefix: str = "scripts/glue",
) -> dict[str, glue.CfnJob]:
    script_base = f"{scripts_prefix.rstrip('/')}/{artifact_version}"

    specs = {
        "entity_resolution": GlueJobSpec(
            construct_id="SilverEntityResolutionJob",
            job_name=jobs_config["entity_resolution"]["name"],
            script_s3_key=f"{script_base}/silver_entity_resolution.py",
            worker_type=jobs_config["entity_resolution"]["worker_type"],
            number_of_workers=int(jobs_config["entity_resolution"]["workers"]),
            timeout_minutes=int(jobs_config["entity_resolution"]["timeout_minutes"]),
            autoscaling=bool(jobs_config["entity_resolution"].get("autoscaling", False)),
        ),
        "dimensions": GlueJobSpec(
            construct_id="SilverDimensionsJob",
            job_name=jobs_config["dimensions"]["name"],
            script_s3_key=f"{script_base}/silver_dimensions.py",
            worker_type=jobs_config["dimensions"]["worker_type"],
            number_of_workers=int(jobs_config["dimensions"]["workers"]),
            timeout_minutes=int(jobs_config["dimensions"]["timeout_minutes"]),
            autoscaling=bool(jobs_config["dimensions"].get("autoscaling", False)),
        ),
        "payroll_summary": GlueJobSpec(
            construct_id="SilverPayrollSummaryJob",
            job_name=jobs_config["payroll_summary"]["name"],
            script_s3_key=f"{script_base}/silver_payroll_summary.py",
            worker_type=jobs_config["payroll_summary"]["worker_type"],
            number_of_workers=int(jobs_config["payroll_summary"]["workers"]),
            timeout_minutes=int(jobs_config["payroll_summary"]["timeout_minutes"]),
            autoscaling=bool(jobs_config["payroll_summary"].get("autoscaling", False)),
        ),
        "timecard_summary": GlueJobSpec(
            construct_id="SilverTimecardSummaryJob",
            job_name=jobs_config["timecard_summary"]["name"],
            script_s3_key=f"{script_base}/silver_timecard_summary.py",
            worker_type=jobs_config["timecard_summary"]["worker_type"],
            number_of_workers=int(jobs_config["timecard_summary"]["workers"]),
            timeout_minutes=int(jobs_config["timecard_summary"]["timeout_minutes"]),
            autoscaling=bool(jobs_config["timecard_summary"].get("autoscaling", True)),
            spark_conf=SPARK_TIMECARD_CONF,
        ),
    }

    return {key: factory.create_job(spec) for key, spec in specs.items()}


def create_silver_workflow(
    scope,
    workflow_name: str,
    jobs: dict[str, glue.CfnJob],
) -> tuple[glue.CfnWorkflow, list[glue.CfnTrigger]]:
    workflow = glue.CfnWorkflow(scope, "SilverWorkflow", name=workflow_name)

    on_demand = glue.CfnTrigger(
        scope,
        "SilverWorkflowOnDemand",
        name=f"{workflow_name}-on-demand",
        type="ON_DEMAND",
        workflow_name=workflow_name,
        actions=[glue.CfnTrigger.ActionProperty(job_name=jobs["entity_resolution"].name)],
    )

    parallel_trigger = glue.CfnTrigger(
        scope,
        "SilverParallelDimensionsPayroll",
        name=f"{workflow_name}-dimensions-payroll",
        type="CONDITIONAL",
        workflow_name=workflow_name,
        actions=[
            glue.CfnTrigger.ActionProperty(job_name=jobs["dimensions"].name),
            glue.CfnTrigger.ActionProperty(job_name=jobs["payroll_summary"].name),
        ],
        predicate=glue.CfnTrigger.PredicateProperty(
            conditions=[
                glue.CfnTrigger.ConditionProperty(
                    logical_operator="EQUALS",
                    job_name=jobs["entity_resolution"].name,
                    state="SUCCEEDED",
                )
            ],
            logical="AND",
        ),
    )
    parallel_trigger.add_dependency(jobs["entity_resolution"])

    timecard_trigger = glue.CfnTrigger(
        scope,
        "SilverTimecardAfterParallel",
        name=f"{workflow_name}-timecard",
        type="CONDITIONAL",
        workflow_name=workflow_name,
        actions=[glue.CfnTrigger.ActionProperty(job_name=jobs["timecard_summary"].name)],
        predicate=glue.CfnTrigger.PredicateProperty(
            conditions=[
                glue.CfnTrigger.ConditionProperty(
                    logical_operator="EQUALS",
                    job_name=jobs["dimensions"].name,
                    state="SUCCEEDED",
                ),
                glue.CfnTrigger.ConditionProperty(
                    logical_operator="EQUALS",
                    job_name=jobs["payroll_summary"].name,
                    state="SUCCEEDED",
                ),
            ],
            logical="AND",
        ),
    )
    timecard_trigger.add_dependency(jobs["dimensions"])
    timecard_trigger.add_dependency(jobs["payroll_summary"])

    return workflow, [on_demand, parallel_trigger, timecard_trigger]


_PARQUET_INPUT_FORMAT = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
_PARQUET_OUTPUT_FORMAT = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat"
_PARQUET_SERDE = "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"


def create_silver_catalog_tables(
    scope,
    account: str,
    database_name: str,
    bucket_name: str,
    silver_prefix: str,
    scale: str = "full",
) -> list[glue.CfnTable]:
    silver_root = f"s3://{bucket_name}/{silver_prefix}/scale={scale}"
    schema = _load_silver_schema()["tables"]

    tables = []
    for name, partitions in (
        ("employee_crosswalk", []),
        ("payroll_summary", ["pay_period_id"]),
        ("timecard_summary", ["pay_period_id"]),
    ):
        columns = _columns_for(schema[name], partitions)
        storage = glue.CfnTable.StorageDescriptorProperty(
            columns=columns,
            location=f"{silver_root}/{name}/",
            input_format=_PARQUET_INPUT_FORMAT,
            output_format=_PARQUET_OUTPUT_FORMAT,
            serde_info=glue.CfnTable.SerdeInfoProperty(serialization_library=_PARQUET_SERDE),
        )
        parameters: dict[str, str] = {"classification": "parquet"}
        # Partition projection lets Athena resolve partitions from the S3 path without a
        # crawler or MSCK REPAIR. pay_period_id values are opaque, so queries against these
        # tables must filter on pay_period_id; Spark path-based reads are unaffected.
        for key in partitions:
            parameters["projection.enabled"] = "true"
            parameters[f"projection.{key}.type"] = "injected"
        table = glue.CfnTable(
            scope,
            f"SilverTable{name.title().replace('_', '')}",
            catalog_id=account,
            database_name=database_name,
            table_input=glue.CfnTable.TableInputProperty(
                name=f"silver_{name}",
                table_type="EXTERNAL_TABLE",
                parameters=parameters,
                partition_keys=[
                    glue.CfnTable.ColumnProperty(name=key, type="string") for key in partitions
                ],
                storage_descriptor=storage,
            ),
        )
        tables.append(table)
    return tables
