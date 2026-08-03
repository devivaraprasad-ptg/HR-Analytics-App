from __future__ import annotations

from pyspark.sql import DataFrame

from hr_common.config import SilverRunConfig
from hr_common.paths import silver_dimensions_path, silver_table_path
from hr_common.storage import write_text


def write_silver_table(
    df: DataFrame,
    cfg: SilverRunConfig,
    table: str,
    partition_cols: list[str] | None = None,
) -> str:
    uri = silver_table_path(cfg, table)
    writer = df.write.mode("overwrite").option("compression", "snappy")
    if partition_cols:
        writer = writer.partitionBy(*partition_cols)
    writer.parquet(uri)
    return uri


def write_dimension_table(df: DataFrame, cfg: SilverRunConfig, table: str) -> str:
    uri = silver_dimensions_path(cfg, table)
    df.write.mode("overwrite").option("compression", "snappy").parquet(uri)
    return uri


def write_meta_json(cfg: SilverRunConfig, filename: str, content: str) -> str:
    uri = f"{cfg.silver_root}/meta/{filename}"
    write_text(cfg, uri, content)
    return uri
