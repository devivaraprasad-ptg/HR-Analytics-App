from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from hr_common.package_meta import PACKAGE_VERSION, WHEEL_FILENAME

INFRA_DIR = Path(__file__).resolve().parent
REPO_ROOT = INFRA_DIR.parent
MEDALLION_CONFIG_PATH = REPO_ROOT / "config" / "medallion.yaml"


def load_medallion_raw() -> dict[str, Any]:
    with open(MEDALLION_CONFIG_PATH, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def bucket_name(account: str, raw: dict[str, Any] | None = None) -> str:
    config = raw or load_medallion_raw()
    template = config["data_lake_bucket"]
    if "{account}" in template:
        return template.replace("{account}", account)
    return template


def glue_job_parameters(scale: str = "full") -> dict[str, str]:
    raw = load_medallion_raw()
    prefixes = raw["prefixes"]
    glue = raw["glue"]
    bucket_template = raw["data_lake_bucket"]
    return {
        "--scale": scale,
        "--data_lake_bucket": bucket_template,
        "--bronze_prefix": prefixes["bronze"],
        "--silver_prefix": prefixes["silver"],
        "--pipeline_version": glue.get("artifact_version", "latest"),
        "--aws_region": raw["aws_region"],
    }


def wheel_s3_key(artifact_version: str) -> str:
    return f"{load_medallion_raw()['prefixes']['wheels']}/{artifact_version}/{WHEEL_FILENAME}"


def package_version() -> str:
    return PACKAGE_VERSION


def ec2_config(raw: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return EC2 Docker-host settings with defaults for optional keys."""
    config = raw or load_medallion_raw()
    ec2 = dict(config.get("ec2") or {})
    defaults: dict[str, Any] = {
        "enabled": True,
        "instance_type": "r6i.xlarge",
        "volume_size_gb": 100,
        "vpc_id": "",
        "subnet_id": "",
        "key_name": "",
        "api_ingress_cidr": "0.0.0.0/0",
        "api_port": 8001,
        "gold_scale": "pilot",
        "cors_origins": "http://localhost:5173,http://127.0.0.1:5173",
        "bedrock_model_id": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
        "app_deploy_prefix": "artifacts/ec2-app",
    }
    for key, value in defaults.items():
        ec2.setdefault(key, value)
    return ec2
