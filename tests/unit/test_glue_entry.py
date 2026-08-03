from __future__ import annotations

import sys
from unittest.mock import MagicMock, patch

import pytest

from hr_common.config import silver_config_from_dict
from phase2.jobs import _glue_step


def test_silver_config_from_dict_without_medallion_yaml():
    """Glue passes every field via job args; medallion.yaml is not in the wheel."""
    cfg = silver_config_from_dict(
        {
            "scale": "full",
            "data_lake_bucket": "hr-poc-bronze-123",
            "aws_region": "us-west-2",
            "bronze_prefix": "bronze",
            "silver_prefix": "silver",
            "pipeline_version": "0.2.0",
            "use_s3": True,
        }
    )
    assert cfg.bronze_root == "s3://hr-poc-bronze-123/bronze/scale=full"


def test_invoke_glue_step_does_not_sys_exit_on_glue():
    with (
        patch.object(_glue_step, "is_glue_runtime", return_value=True),
        patch.object(_glue_step, "run_glue_step", return_value=0) as run,
        patch.object(sys, "exit", side_effect=AssertionError("sys.exit must not run on Glue")),
    ):
        _glue_step.invoke_glue_step("entity_resolution")
    run.assert_called_once_with("entity_resolution", None)


def test_invoke_glue_step_exits_locally():
    with (
        patch.object(_glue_step, "is_glue_runtime", return_value=False),
        patch.object(_glue_step, "run_glue_step", return_value=0),
        patch.object(sys, "exit") as exit_mock,
    ):
        _glue_step.invoke_glue_step("dimensions")
    exit_mock.assert_called_once_with(0)


def test_run_glue_step_skips_commit_on_handler_failure():
    spark = MagicMock()
    cfg = MagicMock()
    mock_awsglue = MagicMock()
    mock_awsglue.utils.getResolvedOptions.return_value = {"JOB_NAME": "test-job"}
    with (
        patch.object(_glue_step, "is_glue_runtime", return_value=True),
        patch.dict(sys.modules, {"awsglue": mock_awsglue, "awsglue.utils": mock_awsglue.utils}),
        patch.object(_glue_step, "init_glue_job", return_value=(MagicMock(), MagicMock())),
        patch.object(_glue_step, "load_config_from_runtime", return_value=cfg),
        patch.object(_glue_step, "create_spark_session", return_value=spark),
        patch.object(_glue_step, "commit_glue_job") as commit,
        patch.dict(
            _glue_step.STEP_HANDLERS,
            {"entity_resolution": MagicMock(side_effect=RuntimeError("boom"))},
        ),
    ):
        with pytest.raises(RuntimeError, match="boom"):
            _glue_step.run_glue_step("entity_resolution")
    commit.assert_not_called()
