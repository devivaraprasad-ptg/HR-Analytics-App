from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aws_cdk import aws_glue as glue
from constructs import Construct

from constants import WHEEL_FILENAME, load_medallion_raw


@dataclass
class GlueJobSpec:
    construct_id: str
    job_name: str
    script_s3_key: str
    worker_type: str
    number_of_workers: int
    timeout_minutes: int
    autoscaling: bool = False
    bookmark_option: str | None = None
    extra_arguments: dict[str, str] | None = None
    spark_conf: str | None = None


class GlueJobFactory:
    """Creates Glue CfnJob resources with shared defaults."""

    def __init__(
        self,
        scope: Construct,
        *,
        role_arn: str,
        bucket_name: str,
        scripts_prefix: str,
        wheels_prefix: str,
        spark_ui_logs_path: str,
        artifact_version: str,
        glue_version: str,
        defaults: dict[str, Any],
        job_parameters: dict[str, str],
        region: str,
        security_configuration_name: str | None = None,
    ) -> None:
        self._scope = scope
        self._role_arn = role_arn
        self._bucket_name = bucket_name
        self._scripts_prefix = scripts_prefix.rstrip("/")
        self._wheels_prefix = wheels_prefix.rstrip("/")
        self._spark_ui_logs_path = spark_ui_logs_path
        self._artifact_version = artifact_version
        self._glue_version = glue_version
        self._defaults = defaults
        self._job_parameters = job_parameters
        self._region = region
        self._security_configuration_name = security_configuration_name

    def create_job(self, spec: GlueJobSpec) -> glue.CfnJob:
        script_location = f"s3://{self._bucket_name}/{spec.script_s3_key}"
        wheel_uri = f"s3://{self._bucket_name}/{self._wheels_prefix}/{self._artifact_version}/{WHEEL_FILENAME}"

        default_args: dict[str, str] = {
            "--job-language": "python",
            "--enable-metrics": str(self._defaults.get("enable_metrics", True)).lower(),
            "--enable-continuous-cloudwatch-log": str(
                self._defaults.get("enable_continuous_logging", True)
            ).lower(),
            "--enable-spark-ui": str(self._defaults.get("enable_spark_ui", True)).lower(),
            "--spark-event-logs-path": self._spark_ui_logs_path,
            "--job-bookmark-option": spec.bookmark_option
            or self._defaults.get("job_bookmark_option", "job-bookmark-enable"),
            "--additional-python-modules": wheel_uri,
            **self._job_parameters,
        }
        if spec.autoscaling:
            default_args["--enable-auto-scaling"] = "true"
        if spec.spark_conf:
            default_args["--conf"] = spec.spark_conf
        if spec.extra_arguments:
            default_args.update(spec.extra_arguments)

        return glue.CfnJob(
            self._scope,
            spec.construct_id,
            name=spec.job_name,
            role=self._role_arn,
            glue_version=self._glue_version,
            number_of_workers=spec.number_of_workers,
            worker_type=spec.worker_type,
            max_retries=int(self._defaults.get("max_retries", 1)),
            timeout=spec.timeout_minutes,
            security_configuration=self._security_configuration_name,
            execution_property=glue.CfnJob.ExecutionPropertyProperty(
                max_concurrent_runs=1,
            ),
            default_arguments=default_args,
            command=glue.CfnJob.JobCommandProperty(
                name="glueetl",
                python_version="3",
                script_location=script_location,
            ),
        )


def medallion_glue_defaults() -> tuple[dict[str, Any], dict[str, Any], str]:
    raw = load_medallion_raw()
    prefixes = raw["prefixes"]
    glue_cfg = raw["glue"]
    return prefixes, glue_cfg, raw["aws_region"]
