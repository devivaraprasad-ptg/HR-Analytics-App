from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from pyspark.sql import DataFrame, SparkSession

from hr_common.config import SilverRunConfig
from hr_common.paths import bronze_hr_csv_uri, bronze_source_csv_uri, bronze_source_path


def _object_exists(uri: str, region: str) -> bool:
    if uri.startswith("s3://"):
        import boto3

        parsed = urlparse(uri)
        response = boto3.client("s3", region_name=region).list_objects_v2(
            Bucket=parsed.netloc, Prefix=parsed.path.lstrip("/"), MaxKeys=1
        )
        return response.get("KeyCount", 0) > 0
    return Path(uri).exists()


def _require(uri: str, cfg: SilverRunConfig, label: str) -> str:
    if not _object_exists(uri, cfg.aws_region):
        raise FileNotFoundError(f"{label} not found: {uri}")
    return uri


def read_hr_csv(spark: SparkSession, cfg: SilverRunConfig, table: str) -> DataFrame:
    uri = _require(bronze_hr_csv_uri(cfg, table), cfg, "Bronze HR table")
    return spark.read.option("header", True).option("inferSchema", False).csv(uri)


def read_source_csv(spark: SparkSession, cfg: SilverRunConfig, source: str, table: str) -> DataFrame:
    uri = _require(bronze_source_csv_uri(cfg, source, table), cfg, "Bronze table")
    return spark.read.option("header", True).option("inferSchema", False).csv(uri)


def read_parquet_dataset(spark: SparkSession, cfg: SilverRunConfig, source: str, table: str) -> DataFrame:
    uri = _require(bronze_source_path(cfg, source, table), cfg, "Bronze parquet table")
    return spark.read.parquet(uri)
