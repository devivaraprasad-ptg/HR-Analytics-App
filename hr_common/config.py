from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from hr_common.package_meta import PACKAGE_VERSION

REPO_ROOT = Path(__file__).resolve().parents[1]
MEDALLION_CONFIG_PATH = REPO_ROOT / "config" / "medallion.yaml"


@dataclass
class MedallionConfig:
    data_lake_bucket: str
    aws_region: str
    bronze_prefix: str
    silver_prefix: str
    gold_import_prefix: str
    scripts_prefix: str
    wheels_prefix: str
    spark_ui_logs_prefix: str
    glue_database_name: str
    glue_workflow_name: str
    glue_version: str
    artifact_version: str
    glue_defaults: dict[str, Any]
    glue_jobs: dict[str, Any]


@dataclass
class SilverRunConfig:
    scale: str
    bronze_dir: str
    silver_dir: str
    data_lake_bucket: str
    aws_region: str
    bronze_prefix: str
    silver_prefix: str
    pipeline_version: str
    use_s3: bool = False

    @property
    def bronze_root(self) -> str:
        if self.use_s3:
            return f"s3://{self.data_lake_bucket}/{self.bronze_prefix}/scale={self.scale}"
        return str(Path(self.bronze_dir) / f"scale={self.scale}")

    @property
    def silver_root(self) -> str:
        if self.use_s3:
            return f"s3://{self.data_lake_bucket}/{self.silver_prefix}/scale={self.scale}"
        return str(Path(self.silver_dir) / f"scale={self.scale}")

    def bronze_table_uri(self, source_system: str, table: str) -> str:
        return f"{self.bronze_root}/source_system={source_system}/{table}"

    def silver_table_uri(self, table: str) -> str:
        return f"{self.silver_root}/{table}"

    def silver_dimension_uri(self, table: str) -> str:
        return f"{self.silver_root}/dimensions/{table}"

    def silver_meta_uri(self, filename: str) -> str:
        return f"{self.silver_root}/meta/{filename}"


def _resolve_bucket_name(template: str, account: str | None = None) -> str:
    if "{account}" in template and account:
        return template.replace("{account}", account)
    return template


def load_medallion_config(path: str | Path | None = None, account: str | None = None) -> MedallionConfig:
    config_path = Path(path) if path else MEDALLION_CONFIG_PATH
    with open(config_path, encoding="utf-8") as handle:
        raw: dict[str, Any] = yaml.safe_load(handle)
    prefixes = raw["prefixes"]
    glue = raw["glue"]
    bucket = _resolve_bucket_name(raw["data_lake_bucket"], account)
    return MedallionConfig(
        data_lake_bucket=bucket,
        aws_region=raw["aws_region"],
        bronze_prefix=prefixes["bronze"],
        silver_prefix=prefixes["silver"],
        gold_import_prefix=prefixes.get("gold_import", "gold_import"),
        scripts_prefix=prefixes["scripts"],
        wheels_prefix=prefixes["wheels"],
        spark_ui_logs_prefix=prefixes["spark_ui_logs"],
        glue_database_name=glue["database_name"],
        glue_workflow_name=glue["workflow_name"],
        glue_version=glue["version"],
        artifact_version=glue.get("artifact_version", "latest"),
        glue_defaults=glue["defaults"],
        glue_jobs=raw.get("jobs", {}),
    )


def silver_config_from_dict(raw: dict[str, Any], medallion: MedallionConfig | None = None) -> SilverRunConfig:
    # medallion.yaml only supplies defaults for keys the caller omits. On Glue every key
    # is passed via job args and the yaml is not shipped in the wheel, so load it lazily
    # to avoid a spurious FileNotFoundError.
    _med_cache: list[MedallionConfig] = [medallion] if medallion else []

    def med_default(attr: str) -> Any:
        if not _med_cache:
            _med_cache.append(load_medallion_config())
        return getattr(_med_cache[0], attr)

    return SilverRunConfig(
        scale=raw["scale"],
        bronze_dir=raw.get("bronze_dir", "data/bronze"),
        silver_dir=raw.get("silver_dir", "data/silver"),
        data_lake_bucket=raw.get("data_lake_bucket") or med_default("data_lake_bucket"),
        aws_region=raw.get("aws_region") or med_default("aws_region"),
        bronze_prefix=raw.get("bronze_prefix") or med_default("bronze_prefix"),
        silver_prefix=raw.get("silver_prefix") or med_default("silver_prefix"),
        pipeline_version=raw.get("pipeline_version") or med_default("artifact_version"),
        use_s3=bool(raw.get("use_s3", False)),
    )


def load_silver_config(path: str | Path) -> SilverRunConfig:
    with open(path, encoding="utf-8") as handle:
        raw: dict[str, Any] = yaml.safe_load(handle)
    return silver_config_from_dict(raw)


@dataclass
class GoldRunConfig(SilverRunConfig):
    gold_import_dir: str = "data/gold_import"
    gold_import_prefix: str = "gold_import"

    @property
    def gold_import_root(self) -> str:
        if self.use_s3:
            return f"s3://{self.data_lake_bucket}/{self.gold_import_prefix}/scale={self.scale}"
        return str(Path(self.gold_import_dir) / f"scale={self.scale}")

    def gold_import_uri(self, *parts: str) -> str:
        base = self.gold_import_root.rstrip("/")
        if parts:
            return f"{base}/{'/'.join(parts)}"
        return base


def gold_config_from_dict(raw: dict[str, Any], medallion: MedallionConfig | None = None) -> GoldRunConfig:
    silver = silver_config_from_dict(raw, medallion)
    med = medallion or load_medallion_config()
    return GoldRunConfig(
        scale=silver.scale,
        bronze_dir=silver.bronze_dir,
        silver_dir=silver.silver_dir,
        gold_import_dir=raw.get("gold_import_dir", "data/gold_import"),
        gold_import_prefix=raw.get("gold_import_prefix", med.gold_import_prefix),
        data_lake_bucket=silver.data_lake_bucket,
        aws_region=silver.aws_region,
        bronze_prefix=silver.bronze_prefix,
        silver_prefix=silver.silver_prefix,
        pipeline_version=silver.pipeline_version,
        use_s3=bool(raw.get("use_s3", False)),
    )


def load_gold_config(path: str | Path) -> GoldRunConfig:
    with open(path, encoding="utf-8") as handle:
        raw: dict[str, Any] = yaml.safe_load(handle)
    return gold_config_from_dict(raw)


def is_glue_runtime() -> bool:
    """True when running inside AWS Glue.

    ``AWS_EXECUTION_ENV`` is not set in every Glue version, so the reliable signal is
    the presence of the ``awsglue`` module, which only exists on Glue workers.
    """
    if os.environ.get("AWS_EXECUTION_ENV"):
        return True
    import importlib.util

    return importlib.util.find_spec("awsglue") is not None


def utc_now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
